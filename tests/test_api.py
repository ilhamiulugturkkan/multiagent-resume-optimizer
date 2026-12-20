"""The HTTP API, with the graph on FakeLLMClient and runs executed inline."""
import io

import pytest
from docx import Document
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from backend.agents.critic import MAX_PASSES
from backend.api.app import create_app
from backend.api.runs import GENERIC_ERROR, RunManager
from backend.graph.pipeline import build_graph, checkpoint_serde
from backend.llm.client import FakeLLMClient
from test_graph import JOB_TEXT, _pdf, bad, fake_llm, ok, rev

ALICE, BOB = {"X-User-Id": "alice"}, {"X-User-Id": "bob"}


class Inline:
    """Runs submitted work at once, so a request returns after the graph has run."""
    def submit(self, fn, *args):
        fn(*args)


class Deferred:
    """Holds submitted work until drain(): shows what a client sees mid-run."""
    def __init__(self):
        self.jobs = []

    def submit(self, fn, *args):
        self.jobs.append((fn, args))

    def drain(self):
        while self.jobs:
            fn, args = self.jobs.pop(0)
            fn(*args)


def client_for(llm, executor=None):
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    return TestClient(create_app(RunManager(graph, lambda: llm, executor or Inline())))


def start(client, pdf=None, headers=ALICE):
    files = {"resume": ("resume.pdf", pdf or _pdf("Test User\nPython, SQL"), "application/pdf")}
    return client.post("/runs", files=files, data={"job_description": JOB_TEXT}, headers=headers)


def docx_text(content: bytes) -> str:
    return "\n".join(p.text for p in Document(io.BytesIO(content)).paragraphs)


@pytest.fixture
def paused_client(sample_resume, sample_job):
    """rw0 is still flagged after the last critic pass, so the run waits for the user."""
    llm = fake_llm(sample_resume, sample_job, critic=[bad("rw0", "SQL")] * MAX_PASSES,
                   revise=[rev("Wrote SQL reports now"), rev("Wrote SQL reports for the team")])
    client = client_for(llm)
    return client, start(client).json()["run_id"]


def test_requests_without_a_user_are_refused(sample_resume, sample_job):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]))
    assert start(client, headers={}).status_code == 401


def test_start_returns_before_the_run_finishes(sample_resume, sample_job):
    executor = Deferred()
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]), executor)
    r = start(client)
    assert r.status_code == 202 and r.json()["status"] == "running"
    run_id = r.json()["run_id"]
    executor.drain()  # the background work
    assert client.get(f"/runs/{run_id}", headers=ALICE).json()["status"] == "done"


def test_run_with_nothing_pending_finishes_and_downloads(sample_resume, sample_job):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]))
    run_id = start(client).json()["run_id"]
    assert client.get(f"/runs/{run_id}", headers=ALICE).json() == {
        "run_id": run_id, "status": "done", "pending": None, "error": None}
    r = client.get(f"/runs/{run_id}/resume.docx", headers=ALICE)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd")
    assert "Wrote SQL reports for the finance team" in docx_text(r.content)


def test_paused_run_shows_pending_rewrites(paused_client):
    client, run_id = paused_client
    body = client.get(f"/runs/{run_id}", headers=ALICE).json()
    assert body["status"] == "awaiting_confirmation"
    assert [p["rewrite_id"] for p in body["pending"]] == ["rw0"]
    assert client.get(f"/runs/{run_id}/resume.docx", headers=ALICE).status_code == 409


def test_approving_finishes_the_run_with_the_rewrite(paused_client):
    client, run_id = paused_client
    r = client.post(f"/runs/{run_id}/decisions", json={"decisions": {"rw0": True}}, headers=ALICE)
    assert r.status_code == 202 and r.json()["status"] == "done"
    docx = client.get(f"/runs/{run_id}/resume.docx", headers=ALICE)
    assert "Wrote SQL reports for the team" in docx_text(docx.content)


def test_a_run_is_answered_once(paused_client):
    client, run_id = paused_client
    answer = {"decisions": {"rw0": False}}
    assert client.post(f"/runs/{run_id}/decisions", json=answer, headers=ALICE).status_code == 202
    assert client.post(f"/runs/{run_id}/decisions", json=answer, headers=ALICE).status_code == 409


@pytest.mark.parametrize("answer", [
    {"decisions": {"rw0": "yes"}}, {"decisions": {"rw0": 1}}, {"decisions": "approve all"},
    {"rw0": True}, {"decisions": {"rw9": True}},
])
def test_malformed_or_unknown_answers_are_refused(paused_client, answer):
    client, run_id = paused_client
    r = client.post(f"/runs/{run_id}/decisions", json=answer, headers=ALICE)
    assert r.status_code == 422
    assert client.get(f"/runs/{run_id}", headers=ALICE).json()["status"] == "awaiting_confirmation"


def test_another_users_run_looks_missing(paused_client):
    client, run_id = paused_client
    assert client.get(f"/runs/{run_id}", headers=BOB).status_code == 404
    assert client.post(f"/runs/{run_id}/decisions", json={"decisions": {"rw0": True}},
                       headers=BOB).status_code == 404
    assert client.get(f"/runs/{run_id}/resume.docx", headers=BOB).status_code == 404
    assert client.get("/runs/nope", headers=ALICE).status_code == 404


def test_bad_file_fails_with_a_message_the_user_can_act_on(sample_resume, sample_job):
    client = client_for(fake_llm(sample_resume, sample_job))
    body = client.get(f"/runs/{start(client, pdf=b'not a pdf').json()['run_id']}",
                      headers=ALICE).json()
    assert body["status"] == "failed" and body["error"] != GENERIC_ERROR


def test_internal_errors_are_not_shown_to_the_user():
    client = client_for(FakeLLMClient({}))  # every agent call raises KeyError
    body = client.get(f"/runs/{start(client).json()['run_id']}", headers=ALICE).json()
    assert body == {"run_id": body["run_id"], "status": "failed", "pending": None,
                    "error": GENERIC_ERROR}
