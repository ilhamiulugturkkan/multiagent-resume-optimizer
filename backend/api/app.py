"""HTTP API: start a run, poll it, answer its questions, download the result.

Run locally: uvicorn backend.api.app:app --reload
"""
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, StrictBool

from backend.api.runs import RunManager, Status
from backend.assembly.docx_render import render_docx
from backend.graph.pipeline import build_graph, checkpoint_serde
from backend.llm.client import LLMClient

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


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


def owned_run(run_id: str, user: str = Depends(current_user), runs: RunManager = Depends(manager)):
    run = runs.get(run_id, user)
    if run is None:
        raise HTTPException(404, "Run not found.")
    return run


def create_app(runs: RunManager | None = None) -> FastAPI:
    app = FastAPI(title="Resume optimizer")
    app.state.manager = runs or RunManager(
        build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde())), LLMClient)

    def view(run) -> RunView:
        pending = app.state.manager.pending(run) if run.status == "awaiting_confirmation" else None
        return RunView(run_id=run.id, status=run.status, pending=pending, error=run.error)

    @app.post("/runs", status_code=202, response_model=RunView)
    async def start_run(resume: UploadFile = File(...), job_description: str = Form(...),
                        user: str = Depends(current_user), runs: RunManager = Depends(manager)):
        return view(runs.start(user, await resume.read(), job_description))

    @app.get("/runs/{run_id}", response_model=RunView)
    def get_run(run=Depends(owned_run)):
        return view(run)

    @app.post("/runs/{run_id}/decisions", status_code=202, response_model=RunView)
    def decide(body: Decisions, run=Depends(owned_run), runs: RunManager = Depends(manager)):
        if run.status != "awaiting_confirmation":
            raise HTTPException(409, f"The run isn't waiting for answers; it is {run.status}.")
        unknown = set(body.decisions) - {p["rewrite_id"] for p in runs.pending(run)}
        if unknown:
            raise HTTPException(422, f"Unknown rewrite ids: {sorted(unknown)}")
        if not runs.decide(run, body.decisions):  # lost a race with another answer
            raise HTTPException(409, "The run was already answered.")
        return view(run)

    @app.get("/runs/{run_id}/resume.docx")
    def download(run=Depends(owned_run), runs: RunManager = Depends(manager)):
        if run.status != "done":
            raise HTTPException(409, f"The resume isn't ready; the run is {run.status}.")
        return Response(render_docx(runs.assembled(run)), media_type=DOCX_TYPE,
                        headers={"Content-Disposition": 'attachment; filename="resume.docx"'})

    return app


app = create_app()
