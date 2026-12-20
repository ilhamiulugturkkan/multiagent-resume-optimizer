"""The runs tables: what the graph's checkpoints don't hold (owner, status, progress events).

Schema changes go through Alembic (backend/migrations), never metadata.create_all in production.
"""
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import (
    JSON, Column, DateTime, ForeignKey, Integer, MetaData, String, Table, Text, URL, delete, func,
    insert, make_url, select, update,
)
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
)

run_events = Table(
    "run_events", metadata,
    Column("run_id", String(32), ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("node", String(64), nullable=False),
    Column("message", Text, nullable=False),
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

    def claim_for_answer(self, run_id: str, decisions: dict[str, bool]) -> bool:
        """One UPDATE checks and claims: of two answers racing, exactly one wins."""
        with self.engine.begin() as c:
            result = c.execute(
                update(runs)
                .where(runs.c.id == run_id, runs.c.status == "awaiting_confirmation")
                .values(status="running", decisions=decisions))
        return result.rowcount == 1

    def add_event(self, run_id: str, node: str, message: str) -> None:
        with self.engine.begin() as c:  # one writer per run: no two events get the same seq
            seq = c.execute(select(func.coalesce(func.max(run_events.c.seq) + 1, 0))
                            .where(run_events.c.run_id == run_id)).scalar_one()
            c.execute(insert(run_events).values(run_id=run_id, seq=seq, node=node, message=message))

    def events_from(self, run_id: str, start: int) -> list[tuple[int, dict]]:
        with self.engine.connect() as c:
            rows = c.execute(select(run_events.c.seq, run_events.c.node, run_events.c.message)
                             .where(run_events.c.run_id == run_id, run_events.c.seq >= start)
                             .order_by(run_events.c.seq)).all()
        return [(r.seq, {"node": r.node, "message": r.message}) for r in rows]

    def unfinished(self) -> list[Run]:
        with self.engine.connect() as c:
            rows = c.execute(select(runs).where(runs.c.status == "running")).mappings().all()
        return [Run(**r) for r in rows]

    def created_before(self, cutoff: datetime) -> list[str]:
        with self.engine.connect() as c:
            return list(c.execute(select(runs.c.id).where(runs.c.created_at < cutoff)).scalars())

    def delete(self, run_id: str) -> None:
        with self.engine.begin() as c:
            c.execute(delete(run_events).where(run_events.c.run_id == run_id))
            c.execute(delete(runs).where(runs.c.id == run_id))
