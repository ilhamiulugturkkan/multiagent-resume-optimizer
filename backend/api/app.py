"""HTTP API: start a run, follow it, answer its questions, download the result.

Run locally (.env holds ANTHROPIC_API_KEY and DATABASE_URL, see .env.example):
    docker compose up -d --wait db
    alembic upgrade head    # needs DATABASE_URL in the shell
    uvicorn backend.api.app:app --reload --env-file .env
"""
import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, StrictBool
from sqlalchemy import create_engine

from backend.api.runs import RunManager
from backend.api.store import Run, RunStore, Status, sqlalchemy_url
from backend.assembly.docx_render import render_docx
from backend.graph.pipeline import build_graph, checkpoint_serde
from backend.llm.client import LLMClient

logger = logging.getLogger(__name__)

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EVENT_CHECK_SECONDS = 0.5  # how often an open stream looks for new events
CLEANUP_EVERY_SECONDS = 3600


class RunView(BaseModel):
    run_id: str
    status: Status
    pending: list[dict] | None = None  # only while awaiting_confirmation
    error: str | None = None


class Decisions(BaseModel):
    decisions: dict[str, StrictBool]  # strict: "yes" or 1 is refused, not read as True


def current_user(x_user_id: str | None = Header(default=None)) -> str:
    """Stand-in until Clerk: trusts a header, so local use only."""
    if not x_user_id:
        raise HTTPException(401, "Not signed in.")
    return x_user_id


def manager(request: Request) -> RunManager:
    return request.app.state.manager


def owned_run(run_id: str, user: str = Depends(current_user),
              runs: RunManager = Depends(manager)) -> Run:
    run = runs.get(run_id, user)
    if run is None:
        raise HTTPException(404, "Run not found.")
    return run


def build_manager(database_url: str):
    """The production wiring: Postgres for both checkpoints and runs. Returns (manager, close)."""
    pool = ConnectionPool(database_url, open=True,  # settings PostgresSaver requires
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    saver = PostgresSaver(pool, serde=checkpoint_serde())
    saver.setup()  # LangGraph's own tables; ours come from Alembic
    engine = create_engine(sqlalchemy_url(database_url), pool_pre_ping=True)
    runs = RunManager(build_graph(checkpointer=saver), RunStore(engine), LLMClient)

    def close():
        # Runs not started yet are cancelled and stay "running": recover() picks them up next time.
        runs.executor.shutdown(wait=True, cancel_futures=True)
        pool.close()
        engine.dispose()
    return runs, close


async def cleanup_forever(runs: RunManager, retention: timedelta) -> None:
    while True:
        try:
            if removed := await run_in_threadpool(runs.cleanup, retention):
                logger.info("cleanup removed %d expired runs", removed)
        except Exception:
            logger.exception("cleanup failed")  # try again next hour
        await asyncio.sleep(CLEANUP_EVERY_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    close = None
    if app.state.manager is None:
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("Set DATABASE_URL, e.g. postgresql://resume:resume@localhost:5432/resume")
        app.state.manager, close = await run_in_threadpool(build_manager, url)
    await run_in_threadpool(app.state.manager.recover)
    retention = timedelta(hours=float(os.environ.get("RETENTION_HOURS", "12")))
    cleanup = asyncio.create_task(cleanup_forever(app.state.manager, retention))
    yield
    cleanup.cancel()
    if close:
        await run_in_threadpool(close)


def create_app(runs: RunManager | None = None) -> FastAPI:
    """Pass a manager to skip the Postgres wiring (tests)."""
    app = FastAPI(title="Resume optimizer", lifespan=lifespan)
    app.state.manager = runs

    def view(run: Run) -> RunView:
        pending = app.state.manager.pending(run.id) if run.status == "awaiting_confirmation" else None
        return RunView(run_id=run.id, status=run.status, pending=pending, error=run.error)

    def fresh_view(run_id: str) -> RunView | None:
        run = app.state.manager.store.get(run_id)
        return view(run) if run else None

    @app.post("/runs", status_code=202, response_model=RunView)
    def start_run(resume: UploadFile = File(...), job_description: str = Form(...),
                  user: str = Depends(current_user), runs: RunManager = Depends(manager)):
        return view(runs.start(user, resume.file.read(), job_description))

    @app.get("/runs/{run_id}", response_model=RunView)
    def get_run(run: Run = Depends(owned_run)):
        return view(run)

    @app.get("/runs/{run_id}/events", response_class=EventSourceResponse)
    async def events(run: Run = Depends(owned_run), runs: RunManager = Depends(manager),
                     last_event_id: str | None = Header(default=None)) -> AsyncIterator[ServerSentEvent]:
        """Progress events as they happen, then one status event, then the stream closes.
        A reconnecting browser sends Last-Event-ID and gets only what it missed."""
        sent = int(last_event_id) + 1 if last_event_id and last_event_id.isdigit() else 0
        while True:
            # the status before the events: a run's last events are saved before its status changes
            current = await run_in_threadpool(runs.store.get, run.id)
            if current is None:  # deleted meanwhile
                return
            for seq, data in await run_in_threadpool(runs.store.events_from, run.id, sent):
                yield ServerSentEvent(data=data, event="progress", id=str(seq))
                sent = seq + 1
            if current.status != "running":
                final = await run_in_threadpool(fresh_view, run.id)
                if final and final.status == current.status:  # else an answer resumed it: go on
                    yield ServerSentEvent(data=final.model_dump(), event="status")
                    return
            await asyncio.sleep(EVENT_CHECK_SECONDS)

    @app.post("/runs/{run_id}/decisions", status_code=202, response_model=RunView)
    def decide(body: Decisions, run: Run = Depends(owned_run), runs: RunManager = Depends(manager)):
        if run.status != "awaiting_confirmation":
            raise HTTPException(409, f"The run isn't waiting for answers; it is {run.status}.")
        unknown = set(body.decisions) - {p["rewrite_id"] for p in runs.pending(run.id)}
        if unknown:
            raise HTTPException(422, f"Unknown rewrite ids: {sorted(unknown)}")
        if not runs.decide(run.id, body.decisions):  # lost a race with another answer
            raise HTTPException(409, "The run was already answered.")
        return fresh_view(run.id)

    @app.get("/runs/{run_id}/resume.docx")
    def download(run: Run = Depends(owned_run), runs: RunManager = Depends(manager)):
        if run.status != "done":
            raise HTTPException(409, f"The resume isn't ready; the run is {run.status}.")
        return Response(render_docx(runs.assembled(run.id)), media_type=DOCX_TYPE,
                        headers={"Content-Disposition": 'attachment; filename="resume.docx"'})

    @app.delete("/runs/{run_id}", status_code=204)
    def delete_run(run: Run = Depends(owned_run), runs: RunManager = Depends(manager)):
        if not runs.delete(run):
            raise HTTPException(409, "The run is still running; delete it when it finishes.")

    return app


app = create_app()
