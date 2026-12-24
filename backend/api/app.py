"""HTTP API: start a run, follow it, answer its questions, download the result.

Run locally (.env holds the variables in .env.example), either all in containers:
    docker compose up --build
or the API on this machine, with reload:
    docker compose up -d --wait db
    python -m backend.api.migrate    # needs DATABASE_URL in the shell
    uvicorn backend.api.app:create_app --factory --reload --env-file .env
"""
import asyncio
import logging
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, StrictBool
from sqlalchemy import create_engine
from starlette.datastructures import UploadFile as StarletteUploadFile

from backend.agents.job_analyst import JobPostingInputError, validate_job_description
from backend.api.auth import AuthError, ClerkVerifier
from backend.api.limits import RateLimiter, StreamLimiter
from backend.api.logs import RequestLog, configure_logging
from backend.api.runs import RunManager
from backend.api.settings import Settings
from backend.api.store import Run, RunStore, Status, sqlalchemy_url
from backend.assembly.docx_render import render_docx
from backend.graph.pipeline import build_graph, checkpoint_serde
from backend.llm.client import TOKEN_CEILING, LLMClient
from backend.text_extraction import MAX_FILE_BYTES

logger = logging.getLogger(__name__)

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EVENT_CHECK_SECONDS = 0.5  # how often an open stream looks for new events
CLEANUP_EVERY_SECONDS = 3600
STREAMS_PER_USER = 5  # open at once: a few tabs
MAX_STREAM_SECONDS = 300  # then it closes; the frontend reconnects with a fresh token
MAX_BODY = 64 * 1024  # any request, unless its route allows more
MAX_UPLOAD_BODY = MAX_FILE_BYTES + 512 * 1024  # the PDF plus the job text and form overhead
RUN_ID = re.compile(r"[0-9a-f]{32}")
EVENT_ID = re.compile(r"[0-9]{1,9}")  # ASCII digits that fit the database column

bearer = HTTPBearer(auto_error=False)  # also adds the "Authorize" button to /docs

# POST /runs reads its form by hand (after auth), so its fields are described for /docs here.
UPLOAD_FORM = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["resume", "job_description"],
    "properties": {"resume": {"type": "string", "format": "binary"},
                   "job_description": {"type": "string"}}}}}}}


class Tokens(BaseModel):
    input: int
    output: int
    total: int
    cost_usd: float
    budget: int  # the ceiling one run may use


class RunView(BaseModel):
    run_id: str
    status: Status
    tokens: Tokens
    pending: list[dict] | None = None  # only while awaiting_confirmation
    draft: dict | None = None  # the resume to review them in, same condition
    report: dict | None = None  # once done: score before and after, changes, refusals
    error: str | None = None


class RunSummary(BaseModel):
    """One line in the user's list of runs."""
    run_id: str
    status: Status
    title: str | None  # the job title, once Job Analyst has read the post
    created_at: datetime
    expires_at: datetime  # when cleanup deletes it
    tokens: Tokens


class Usage(BaseModel):
    runs_left: int  # what can still start today: the user's limit or the service's, if lower
    runs_per_day: int


class Decisions(BaseModel):
    decisions: dict[str, StrictBool]  # strict: "yes" or 1 is refused, not read as True


def current_user(request: Request,
                 credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    """The Clerk user id from the Bearer token, after the per-IP and per-user rate limits."""
    # Before the token: checking a forged one costs work too
    ip = request.client.host if request.client else "unknown"
    if wait := request.app.state.ip_limiter.retry_after(ip):
        raise HTTPException(429, "Too many requests.", headers={"Retry-After": str(wait)})
    if credentials is None:
        raise HTTPException(401, "Not signed in.", headers={"WWW-Authenticate": "Bearer"})
    try:
        user = request.app.state.verifier.verify(credentials.credentials)
    except AuthError:
        raise HTTPException(401, "Not signed in.", headers={"WWW-Authenticate": "Bearer"})
    request.state.user = user  # for the access log
    if wait := request.app.state.limiter.retry_after(user):
        raise HTTPException(429, "Too many requests.", headers={"Retry-After": str(wait)})
    return user


def manager(request: Request) -> RunManager:
    return request.app.state.manager


def owned_run(run_id: str, user: str = Depends(current_user),
              runs: RunManager = Depends(manager)) -> Run:
    run = runs.get(run_id, user) if RUN_ID.fullmatch(run_id) else None  # malformed: no DB call
    if run is None:
        raise HTTPException(404, "Run not found.")
    return run


async def stream_slot(request: Request, user: str = Depends(current_user)):
    """Holds one of the user's stream slots until the response ends, however it ends."""
    streams = request.app.state.streams
    if not streams.acquire(user):
        raise HTTPException(429, "Too many open progress streams.", headers={"Retry-After": "5"})
    try:
        yield
    finally:
        streams.release(user)


def build_manager(database_url: str):
    """The production wiring: Postgres for both checkpoints and runs. Returns (manager, close).
    The tables must exist already: backend.api.migrate creates them."""
    pool = ConnectionPool(database_url, open=True,  # settings PostgresSaver requires
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    saver = PostgresSaver(pool, serde=checkpoint_serde())
    engine = create_engine(sqlalchemy_url(database_url), pool_pre_ping=True,
                           hide_parameters=True)  # values stay out of its error messages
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
        app.state.manager, close = await run_in_threadpool(build_manager,
                                                           app.state.settings.database_url)
    await run_in_threadpool(app.state.manager.recover)
    cleanup = asyncio.create_task(cleanup_forever(app.state.manager, app.state.settings.retention))
    yield
    cleanup.cancel()
    if close:
        await run_in_threadpool(close)


def create_app(settings: Settings | None = None, runs: RunManager | None = None,
               verifier: ClerkVerifier | None = None) -> FastAPI:
    """With no arguments, everything comes from the environment. Tests pass their own."""
    if settings is None:
        configure_logging()
        settings = Settings.from_env()
    docs = {} if settings.dev_mode else {"openapi_url": None, "docs_url": None, "redoc_url": None}
    app = FastAPI(title="Resume optimizer", lifespan=lifespan, max_body_size=MAX_BODY, **docs)
    app.state.settings = settings
    app.state.manager = runs
    app.state.verifier = verifier or ClerkVerifier(settings.clerk_issuer, settings.allowed_origins,
                                                   require_azp=not settings.dev_mode)
    app.state.limiter = RateLimiter(settings.requests_per_minute)
    app.state.ip_limiter = RateLimiter(settings.requests_per_minute_per_ip)
    app.state.streams = StreamLimiter(STREAMS_PER_USER)
    app.add_middleware(  # only our frontend may call from a browser; no cookies are used
        CORSMiddleware, allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
        expose_headers=["X-Request-ID"])  # the frontend can show it with an error
    app.add_middleware(RequestLog)  # added last, so outermost: it sees every response

    @app.get("/health")
    def health():
        """Liveness: the process answers. No database, so a database outage doesn't
        make the platform restart healthy containers."""
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        """Readiness: the database answers. The load balancer sends traffic only then."""
        try:
            app.state.manager.store.ping()
        except Exception:
            logger.exception("readiness check failed")
            raise HTTPException(503, "Not ready.")
        return {"status": "ok"}

    def tokens_of(run: Run) -> Tokens:
        return Tokens(input=run.input_tokens, output=run.output_tokens,
                      total=run.input_tokens + run.output_tokens,
                      cost_usd=round(run.cost_usd, 4), budget=TOKEN_CEILING)

    def view(run: Run) -> RunView:
        tokens = tokens_of(run)
        if run.status == "done":
            return RunView(run_id=run.id, status=run.status, tokens=tokens,
                           report=app.state.manager.report(run.id))
        if run.status != "awaiting_confirmation":
            return RunView(run_id=run.id, status=run.status, tokens=tokens, error=run.error)
        runs = app.state.manager
        return RunView(run_id=run.id, status=run.status, tokens=tokens, pending=runs.pending(run.id),
                       draft=runs.draft(run.id), error=run.error)

    def fresh_view(run_id: str) -> RunView | None:
        run = app.state.manager.store.get(run_id)
        return view(run) if run else None

    @app.post("/runs", status_code=202, response_model=RunView, max_body_size=MAX_UPLOAD_BODY,
              openapi_extra=UPLOAD_FORM)
    async def start_run(request: Request, user: str = Depends(current_user),
                        runs: RunManager = Depends(manager)):
        # The body is read here, after the token passed: anonymous uploads are refused unread.
        async with request.form(max_files=1, max_fields=1) as form:
            resume, job_description = form.get("resume"), form.get("job_description")
            if not isinstance(resume, StarletteUploadFile) or not isinstance(job_description, str):
                raise HTTPException(422, "Send the resume file and the job description.")
            pdf = await resume.read(MAX_FILE_BYTES + 1)
        return await run_in_threadpool(admit, user, pdf, job_description, runs)

    def admit(user: str, pdf: bytes, job_description: str, runs: RunManager) -> RunView:
        # Checks that cost nothing come first; a rejected request never uses up a run.
        if len(pdf) > MAX_FILE_BYTES:
            raise HTTPException(413, f"The resume must be at most {MAX_FILE_BYTES // 2**20} MB.")
        if not pdf.startswith(b"%PDF-"):  # the bytes, not the filename or the claimed type
            raise HTTPException(415, "The resume must be a PDF.")
        try:
            job_description = validate_job_description(job_description)
        except JobPostingInputError as e:
            raise HTTPException(422, str(e))
        full = runs.store.take_run_quota(user, settings.runs_per_user_per_day, settings.runs_per_day)
        if full == "user":
            raise HTTPException(429, f"You've used your {settings.runs_per_user_per_day} runs "
                                     "for today. Try again tomorrow (UTC).")
        if full == "all":
            raise HTTPException(429, "The service has reached its daily limit. Try again tomorrow.")
        return view(runs.start(user, pdf, job_description))

    @app.get("/usage", response_model=Usage)
    def usage(user: str = Depends(current_user), runs: RunManager = Depends(manager)):
        mine = settings.runs_per_user_per_day - runs.store.runs_used(f"user:{user}")
        everyone = settings.runs_per_day - runs.store.runs_used("all")
        return Usage(runs_left=max(0, min(mine, everyone)),
                     runs_per_day=settings.runs_per_user_per_day)

    @app.get("/runs", response_model=list[RunSummary])
    def list_runs(user: str = Depends(current_user), runs: RunManager = Depends(manager)):
        """The user's runs that cleanup hasn't deleted yet, newest first."""
        since = datetime.now(timezone.utc) - settings.retention  # cleanup runs hourly: hide the stragglers
        mine = runs.store.owned_since(user, since)
        titles = runs.store.job_titles([r.id for r in mine])
        out = []
        for r in mine:
            created = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
            out.append(RunSummary(run_id=r.id, status=r.status, title=titles.get(r.id), created_at=created,
                                  expires_at=created + settings.retention, tokens=tokens_of(r)))
        return out

    @app.get("/runs/{run_id}", response_model=RunView)
    def get_run(run: Run = Depends(owned_run)):
        return view(run)

    @app.get("/runs/{run_id}/events", response_class=EventSourceResponse,
             dependencies=[Depends(stream_slot)])
    async def events(run: Run = Depends(owned_run), runs: RunManager = Depends(manager),
                     last_event_id: str | None = Header(default=None)) -> AsyncIterator[ServerSentEvent]:
        """Progress events as they happen, then one status event, then the stream closes.
        A reconnecting browser sends Last-Event-ID and gets only what it missed.
        The token is checked when the stream opens; a reconnect sends a fresh one."""
        sent = int(last_event_id) + 1 if last_event_id and EVENT_ID.fullmatch(last_event_id) else 0
        closes_at = time.monotonic() + MAX_STREAM_SECONDS
        while time.monotonic() < closes_at:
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
