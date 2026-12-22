"""The runs tables: what the graph's checkpoints don't hold (owner, status, progress events).

Schema changes go through Alembic (backend/migrations), never metadata.create_all in production.
"""
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import (
    JSON, Column, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text, URL, delete, func,
    insert, make_url, select, text, update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine

Status = Literal["running", "awaiting_confirmation", "done", "failed"]

metadata = MetaData()

runs = Table(
    "runs", metadata,
    Column("id", String(32), primary_key=True),
    Column("owner", String(255), nullable=False, index=True),
    Column("status", String(32), nullable=False),
    Column("error", Text),
    Column("decisions", JSON),  # saved before resuming, so a crash can't lose the answer
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("recoveries", Integer, nullable=False, server_default="0"),  # restarts it was resumed after
    # LLM use, summed over every step; kept here, so a restart doesn't lose the count
    Column("input_tokens", Integer, nullable=False, server_default="0"),
    Column("output_tokens", Integer, nullable=False, server_default="0"),
    Column("cost_usd", Float, nullable=False, server_default="0"),
)

run_events = Table(
    "run_events", metadata,
    Column("run_id", String(32), ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("node", String(64), nullable=False),
    Column("message", Text, nullable=False),
    Column("data", JSON, nullable=False, server_default="{}"),  # the numbers behind the message
)


# Runs started per UTC day. Kept apart from runs: those are deleted after 12h, the count isn't.
daily_usage = Table(
    "daily_usage", metadata,
    Column("key", String(255), primary_key=True),  # "user:<id>" or "all"
    Column("day", String(10), primary_key=True),  # YYYY-MM-DD, UTC
    Column("runs", Integer, nullable=False),
)


@dataclass(frozen=True)
class Run:
    """A row as read: a snapshot, so read it again to see changes."""
    id: str
    owner: str
    status: Status
    error: str | None
    decisions: dict[str, bool] | None
    created_at: datetime
    recoveries: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


def ours(name, type_, parent_names) -> bool:
    """Alembic filter: LangGraph's checkpoint tables share the database but aren't ours.
    Without it, autogenerate would write migrations that drop them."""
    return type_ != "table" or name in metadata.tables


def sqlalchemy_url(url: str) -> URL:
    """One DATABASE_URL for both libraries: postgresql://... means psycopg 3 to SQLAlchemy."""
    u = make_url(url)
    return u.set(drivername="postgresql+psycopg") if u.drivername == "postgresql" else u


class RunStore:
    def __init__(self, engine: Engine):
        self.engine = engine

    def ping(self) -> None:
        with self.engine.connect() as c:
            c.execute(text("SELECT 1"))

    def create(self, owner: str) -> Run:
        run = Run(id=uuid.uuid4().hex, owner=owner, status="running", error=None,  # random id
                  decisions=None, created_at=datetime.now(timezone.utc))
        with self.engine.begin() as c:
            c.execute(insert(runs).values(**asdict(run)))
        return run

    def get(self, run_id: str) -> Run | None:
        with self.engine.connect() as c:
            row = c.execute(select(runs).where(runs.c.id == run_id)).mappings().first()
        return Run(**row) if row else None

    def set_status(self, run_id: str, status: Status, error: str | None = None) -> None:
        with self.engine.begin() as c:
            c.execute(update(runs).where(runs.c.id == run_id).values(status=status, error=error))

    def add_recovery(self, run_id: str) -> int:
        """Count one more restart this run is resumed after. Returns the new count."""
        with self.engine.begin() as c:
            return c.execute(update(runs).where(runs.c.id == run_id)
                             .values(recoveries=runs.c.recoveries + 1)
                             .returning(runs.c.recoveries)).scalar_one()

    def claim_for_answer(self, run_id: str, decisions: dict[str, bool]) -> bool:
        """One UPDATE checks and claims: of two answers racing, exactly one wins."""
        with self.engine.begin() as c:
            result = c.execute(
                update(runs)
                .where(runs.c.id == run_id, runs.c.status == "awaiting_confirmation")
                .values(status="running", decisions=decisions))
        return result.rowcount == 1

    def add_event(self, run_id: str, node: str, message: str, data: dict | None = None,
                  tokens: dict | None = None) -> None:
        """tokens: what this step used ({input, output, cost_usd}); shown with the event and
        added to the run's totals in the same transaction."""
        data = (data or {}) | ({"tokens": tokens} if tokens else {})
        with self.engine.begin() as c:  # one writer per run: no two events get the same seq
            if tokens:
                self._add_tokens(c, run_id, tokens)
            seq = c.execute(select(func.coalesce(func.max(run_events.c.seq) + 1, 0))
                            .where(run_events.c.run_id == run_id)).scalar_one()
            c.execute(insert(run_events).values(run_id=run_id, seq=seq, node=node, message=message,
                                                data=data))

    def add_tokens(self, run_id: str, tokens: dict) -> None:
        with self.engine.begin() as c:
            self._add_tokens(c, run_id, tokens)

    @staticmethod
    def _add_tokens(c, run_id: str, tokens: dict) -> None:
        c.execute(update(runs).where(runs.c.id == run_id).values(
            input_tokens=runs.c.input_tokens + tokens["input"],
            output_tokens=runs.c.output_tokens + tokens["output"],
            cost_usd=runs.c.cost_usd + tokens["cost_usd"]))

    def events_from(self, run_id: str, start: int) -> list[tuple[int, dict]]:
        with self.engine.connect() as c:
            rows = c.execute(select(run_events.c.seq, run_events.c.node, run_events.c.message,
                                   run_events.c.data)
                             .where(run_events.c.run_id == run_id, run_events.c.seq >= start)
                             .order_by(run_events.c.seq)).all()
        return [(r.seq, {"node": r.node, "message": r.message, "data": r.data}) for r in rows]

    def unfinished(self) -> list[Run]:
        with self.engine.connect() as c:
            rows = c.execute(select(runs).where(runs.c.status == "running")).mappings().all()
        return [Run(**r) for r in rows]

    def owned_since(self, owner: str, since: datetime, limit: int = 20) -> list[Run]:
        """The owner's runs started after `since`, newest first."""
        with self.engine.connect() as c:
            rows = c.execute(select(runs).where(runs.c.owner == owner, runs.c.created_at >= since)
                             .order_by(runs.c.created_at.desc()).limit(limit)).mappings().all()
        return [Run(**r) for r in rows]

    def job_titles(self, run_ids: list[str]) -> dict[str, str]:
        """Run id -> the job title its Job Analyst found, for runs that got that far."""
        if not run_ids:
            return {}
        with self.engine.connect() as c:
            rows = c.execute(select(run_events.c.run_id, run_events.c.data).where(
                run_events.c.run_id.in_(run_ids), run_events.c.node == "job_analyst")).all()
        return {r.run_id: r.data["title"] for r in rows if isinstance(r.data, dict) and r.data.get("title")}

    def created_before(self, cutoff: datetime) -> list[str]:
        with self.engine.connect() as c:
            return list(c.execute(select(runs.c.id).where(runs.c.created_at < cutoff)).scalars())

    def take_run_quota(self, owner: str, per_user: int, total: int, day: str | None = None) -> str | None:
        """Count one run start against the user's and everyone's daily limit.
        None if allowed; else which limit is full ("user" or "all"), and nothing is counted."""
        day = day or datetime.now(timezone.utc).date().isoformat()
        with self.engine.connect() as c, c.begin() as tx:
            for key, limit, name in ((f"user:{owner}", per_user, "user"), ("all", total, "all")):
                if not self._take(c, key, day, limit):
                    tx.rollback()  # the user's count from this call is undone too
                    return name
        return None

    @staticmethod
    def _take(c, key: str, day: str, limit: int) -> bool:
        """Insert 1, or add 1 only while under the limit: check and count in one statement,
        so two requests at once can't both take the last run."""
        if limit <= 0:
            return False
        insert_for = {"postgresql": pg_insert, "sqlite": sqlite_insert}[c.dialect.name]
        stmt = insert_for(daily_usage).values(key=key, day=day, runs=1)
        stmt = stmt.on_conflict_do_update(index_elements=["key", "day"],
                                          set_={"runs": daily_usage.c.runs + 1},
                                          where=daily_usage.c.runs < limit)
        # RETURNING, not rowcount: psycopg reports -1 rows for INSERT ... ON CONFLICT
        return c.execute(stmt.returning(daily_usage.c.runs)).first() is not None

    def runs_used(self, key: str, day: str | None = None) -> int:
        """Runs started today under a quota key ("user:<id>" or "all")."""
        day = day or datetime.now(timezone.utc).date().isoformat()
        with self.engine.connect() as c:
            return c.execute(select(daily_usage.c.runs).where(
                daily_usage.c.key == key, daily_usage.c.day == day)).scalar() or 0

    def prune_usage(self, before_day: str) -> None:
        with self.engine.begin() as c:
            c.execute(delete(daily_usage).where(daily_usage.c.day < before_day))

    def delete(self, run_id: str) -> None:
        with self.engine.begin() as c:
            c.execute(delete(run_events).where(run_events.c.run_id == run_id))
            c.execute(delete(runs).where(runs.c.id == run_id))
