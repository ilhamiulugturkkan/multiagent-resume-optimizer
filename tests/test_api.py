"""The HTTP API, with the graph on FakeLLMClient and runs executed inline."""
import io
import json
import threading
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor

import pymupdf
import pytest
from docx import Document
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from backend.agents.critic import MAX_PASSES
from backend.api import app as api
from backend.api.app import create_app
from backend.api.runs import GENERIC_ERROR, RunManager
from backend.graph.pipeline import build_graph, checkpoint_serde
from backend.api.settings import Settings
from backend.llm.client import FakeLLMClient
from test_auth import ISSUER, ORIGIN, bearer, verifier
from test_graph import JOB_TEXT, _pdf, bad, fake_llm, ok, rev

ALICE, BOB = bearer("user_alice"), bearer("user_bob")
NO_TOKENS = {"input": 0, "output": 0, "total": 0, "cost_usd": 0.0, "budget": 200_000}


def settings(**changes) -> Settings:
    """Limits high enough to stay out of the way unless a test lowers one."""
    return replace(Settings(database_url="unused", clerk_issuer=ISSUER, allowed_origins=(ORIGIN,),
                            runs_per_user_per_day=100, runs_per_day=1000,
                            requests_per_minute=10_000, requests_per_minute_per_ip=10_000), **changes)


class Inline:
    """Runs submitted work at once, so a request returns after the graph has run."""
    def submit(self, fn, *args):
        fn(*args)

    def shutdown(self, **_):
        pass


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


@pytest.fixture
def client_for(store):
    def make(llm, executor=None, **limits):
        graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
        runs = RunManager(graph, store, lambda: llm, executor or Inline())
        return TestClient(create_app(settings(**limits), runs, verifier()))
    return make


def start(client, pdf=None, headers=ALICE):
    files = {"resume": ("resume.pdf", pdf or _pdf("Test User\nPython, SQL"), "application/pdf")}
    return client.post("/runs", files=files, data={"job_description": JOB_TEXT}, headers=headers)


def docx_text(content: bytes) -> str:
    return "\n".join(p.text for p in Document(io.BytesIO(content)).paragraphs)


@pytest.fixture
def paused_client(sample_resume, sample_job, client_for):
    """rw0 is still flagged after the last critic pass, so the run waits for the user."""
    llm = fake_llm(sample_resume, sample_job, critic=[bad("rw0", "SQL")] * MAX_PASSES,
                   revise=[rev("Wrote SQL reports now"), rev("Wrote SQL reports for the team")])
    client = client_for(llm)
    return client, start(client).json()["run_id"]


def test_requests_without_a_user_are_refused(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]))
    assert start(client, headers={}).status_code == 401


def test_start_returns_before_the_run_finishes(sample_resume, sample_job, client_for):
    executor = Deferred()
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]), executor)
    r = start(client)
    assert r.status_code == 202 and r.json()["status"] == "running"
    run_id = r.json()["run_id"]
    executor.drain()  # the background work
    assert client.get(f"/runs/{run_id}", headers=ALICE).json()["status"] == "done"


def test_run_with_nothing_pending_finishes_and_downloads(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]))
    run_id = start(client).json()["run_id"]
    assert client.get(f"/runs/{run_id}", headers=ALICE).json() == {
        "run_id": run_id, "status": "done", "pending": None, "draft": None, "error": None,
        "tokens": NO_TOKENS, "report": client.get(f"/runs/{run_id}", headers=ALICE).json()["report"]}
    r = client.get(f"/runs/{run_id}/resume.docx", headers=ALICE)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd")
    assert "Wrote SQL reports for the finance team" in docx_text(r.content)


def test_paused_run_shows_pending_rewrites(paused_client):
    client, run_id = paused_client
    body = client.get(f"/runs/{run_id}", headers=ALICE).json()
    assert body["status"] == "awaiting_confirmation"
    assert [p["rewrite_id"] for p in body["pending"]] == ["rw0"]
    assert client.get(f"/runs/{run_id}/resume.docx", headers=ALICE).status_code == 409


def test_paused_run_shows_the_resume_to_review_it_in(paused_client):
    client, run_id = paused_client
    draft = client.get(f"/runs/{run_id}", headers=ALICE).json()["draft"]
    bullets = [b for s in draft["sections"] for e in s.get("entries", []) for b in e["bullets"]]
    assert {"id": "exp1-b0", "text": "Wrote SQL reports", "pending": "rw0"} in bullets


def test_the_draft_is_gone_once_answered(paused_client):
    client, run_id = paused_client
    r = client.post(f"/runs/{run_id}/decisions", json={"decisions": {"rw0": True}}, headers=ALICE)
    assert r.json()["draft"] is None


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


def test_a_pdf_the_parser_refuses_fails_with_a_message_the_user_can_act_on(
        sample_resume, sample_job, client_for):
    doc = pymupdf.open()
    for _ in range(6):  # one page over the limit: only opening the PDF finds that out
        doc.new_page()
    client = client_for(fake_llm(sample_resume, sample_job))
    body = client.get(f"/runs/{start(client, pdf=doc.tobytes()).json()['run_id']}",
                      headers=ALICE).json()
    assert body["status"] == "failed" and body["error"] == "PDF has 6 pages; the limit is 5."


def test_a_run_that_cannot_build_its_llm_client_fails_instead_of_hanging(store):
    def broken():
        raise TypeError("bad client settings")
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    with ThreadPoolExecutor(1) as executor:  # a real one: it swallows what escapes the job
        run = RunManager(graph, store, broken, executor).start("alice", _pdf("x"), JOB_TEXT)
    assert store.get(run.id).status == "failed" and store.get(run.id).error == GENERIC_ERROR


def test_internal_errors_are_not_shown_to_the_user(client_for):
    client = client_for(FakeLLMClient({}))  # every agent call raises KeyError
    body = client.get(f"/runs/{start(client).json()['run_id']}", headers=ALICE).json()
    assert body == {"run_id": body["run_id"], "status": "failed", "pending": None,
                    "draft": None, "error": GENERIC_ERROR, "tokens": NO_TOKENS, "report": None}


# ---- progress stream (SSE) ----
def stream(client, run_id, headers=ALICE):
    """Reads the event stream to its end: [(event, id, data)]. ':' lines are keep-alive pings."""
    with client.stream("GET", f"/runs/{run_id}/events", headers=headers) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        text = "".join(r.iter_text())
    events = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if fields:
            events.append((fields["event"], fields.get("id"), json.loads(fields["data"])))
    return events


def test_stream_replays_progress_then_ends_with_the_status(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]))
    run_id = start(client).json()["run_id"]
    *progress, (kind, _, status) = stream(client, run_id)
    assert [e[0] for e in progress] == ["progress"] * len(progress)
    assert [e[1] for e in progress] == [str(i) for i in range(len(progress))]
    nodes = [e[2]["node"] for e in progress]
    assert set(nodes[:2]) == {"parser", "job_analyst"}  # parallel: either order
    assert nodes[2:] == ["gap_analyzer", "rewriter", "critic", "finalize", "confirm", "assemble", "rescore"]
    assert progress[-1][2]["message"].startswith("final score")
    data = {e[2]["node"]: {k: v for k, v in e[2]["data"].items() if k != "tokens"} for e in progress}
    assert data["gap_analyzer"]["score"] >= 0 and data["rewriter"] == {"drafted": 1, "dropped": 0}
    assert data["critic"] == {"pass": 1, "flagged": 0, "unjudged": 0}
    assert data["finalize"] == {"accepted": 1, "pending": 0}
    assert kind == "status" and status["status"] == "done"


def test_stream_stops_at_the_pause_and_resumes_after_the_answer(paused_client):
    client, run_id = paused_client
    events = stream(client, run_id)
    assert events[-1][0] == "status" and events[-1][2]["status"] == "awaiting_confirmation"
    assert [p["rewrite_id"] for p in events[-1][2]["pending"]] == ["rw0"]
    last_id = events[-2][1]
    client.post(f"/runs/{run_id}/decisions", json={"decisions": {"rw0": True}}, headers=ALICE)
    # what a reconnecting browser does: only the events after the last one it saw
    rest = stream(client, run_id, headers={**ALICE, "Last-Event-ID": last_id})
    assert [e[2].get("node") for e in rest[:-1]] == ["confirm", "assemble", "rescore"]
    assert rest[0][1] == str(int(last_id) + 1) and rest[-1][2]["status"] == "done"


def test_stream_waits_for_a_run_still_executing(sample_resume, sample_job, monkeypatch, client_for):
    monkeypatch.setattr(api, "EVENT_CHECK_SECONDS", 0.01)
    gate = threading.Event()

    class SlowLLM(FakeLLMClient):
        def call(self, agent_name, *args, **kwargs):
            gate.wait(5)  # the run stalls until the stream is open
            return super().call(agent_name, *args, **kwargs)

    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")], cls=SlowLLM)
    with ThreadPoolExecutor(max_workers=1) as pool:  # a real background thread
        client = client_for(llm, pool)
        run_id = start(client).json()["run_id"]
        threading.Timer(0.2, gate.set).start()
        events = stream(client, run_id)
    assert len(events) == 10 and events[-1][2]["status"] == "done"


def test_another_users_stream_looks_missing(paused_client):
    client, run_id = paused_client
    assert client.get(f"/runs/{run_id}/events", headers=BOB).status_code == 404


# ---- delete ----
def test_owner_deletes_a_run_and_its_resume(paused_client):
    client, run_id = paused_client
    graph = client.app.state.manager.graph
    assert client.delete(f"/runs/{run_id}", headers=BOB).status_code == 404
    assert client.delete(f"/runs/{run_id}", headers=ALICE).status_code == 204
    assert client.get(f"/runs/{run_id}", headers=ALICE).status_code == 404
    assert graph.get_state({"configurable": {"thread_id": run_id}}).values == {}  # checkpoints too


def test_a_running_run_cannot_be_deleted(sample_resume, sample_job, client_for):
    executor = Deferred()
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]), executor)
    run_id = start(client).json()["run_id"]
    assert client.delete(f"/runs/{run_id}", headers=ALICE).status_code == 409
    executor.drain()
    assert client.delete(f"/runs/{run_id}", headers=ALICE).status_code == 204


# ---- security: auth, input checks, quotas, rate limit, CORS ----
def test_a_bad_token_is_refused_with_a_bearer_challenge(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job))
    r = client.get("/runs/" + "0" * 32, headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def test_an_anonymous_upload_is_refused(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job))
    assert start(client, pdf=b"%PDF-" + b"0" * 4_000_000, headers={}).status_code == 401


@pytest.mark.parametrize("pdf, status", [
    (b"GIF89a not a pdf", 415),  # checked by its bytes, whatever the filename says
    (b"%PDF-" + b"0" * (5 * 2**20), 413),  # over the 5 MB file limit
    (b"%PDF-" + b"0" * (6 * 2**20), 413),  # over the whole-request limit: stopped while reading
])
def test_uploads_are_checked_before_a_run_starts(sample_resume, sample_job, client_for, pdf, status):
    client = client_for(fake_llm(sample_resume, sample_job), runs_per_user_per_day=1)
    assert start(client, pdf=pdf).status_code == status
    assert start(client).status_code == 202  # the refused upload didn't use up today's run


@pytest.mark.parametrize("job", ["too short", "word " * 7000])
def test_job_descriptions_are_checked_before_a_run_starts(sample_resume, sample_job, client_for, job):
    client = client_for(fake_llm(sample_resume, sample_job))
    files = {"resume": ("r.pdf", _pdf("Test User"), "application/pdf")}
    r = client.post("/runs", files=files, data={"job_description": job}, headers=ALICE)
    assert r.status_code == 422 and "Job description is too" in r.json()["detail"]


def test_missing_form_fields_are_refused(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job))
    r = client.post("/runs", data={"job_description": JOB_TEXT}, headers=ALICE)
    assert r.status_code == 422


def test_each_user_has_a_daily_run_limit(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")] * 3),
                        runs_per_user_per_day=2)
    assert [start(client).status_code for _ in range(3)] == [202, 202, 429]
    assert "used your 2 runs" in start(client).json()["detail"]
    assert start(client, headers=BOB).status_code == 202  # per user


def test_each_step_shows_its_tokens_and_the_run_adds_them_up(sample_resume, sample_job, client_for):
    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")])
    llm.tokens_per_call = (1000, 100)
    client = client_for(llm)
    run_id = start(client).json()["run_id"]
    *progress, (_, _, status) = stream(client, run_id)
    used = {e[2]["node"]: e[2]["data"].get("tokens") for e in progress}
    assert (used["critic"]["input"], used["critic"]["output"]) == (1000, 100)  # one call
    assert used["finalize"] is None and used["assemble"] is None  # code only, no LLM
    calls = len(llm.calls)
    total = status["tokens"]
    assert (total["input"], total["output"], total["total"]) == (1000 * calls, 100 * calls, 1100 * calls)
    steps = sum(t["cost_usd"] for t in used.values() if t)
    assert total["cost_usd"] == pytest.approx(steps, abs=1e-4) and steps > 0


def test_a_failed_run_still_counts_the_tokens_it_spent(client_for):
    llm = FakeLLMClient({}, tokens_per_call=(500, 50))  # each call is billed, then raises
    client = client_for(llm)
    body = client.get(f"/runs/{start(client).json()['run_id']}", headers=ALICE).json()
    assert body["status"] == "failed" and body["tokens"]["input"] == 500 * len(llm.calls) > 0


def test_users_see_their_own_recent_runs_newest_first(sample_resume, sample_job, client_for, store):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import update
    from backend.api.store import runs as runs_table
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")] * 4))
    old, first, second = (start(client).json()["run_id"] for _ in range(3))
    start(client, headers=BOB)
    with store.engine.begin() as c:  # one run is past the 12 hours; cleanup just hasn't come by yet
        c.execute(update(runs_table).where(runs_table.c.id == old)
                  .values(created_at=datetime.now(timezone.utc) - timedelta(hours=13)))
        c.execute(update(runs_table).where(runs_table.c.id == first)
                  .values(created_at=datetime.now(timezone.utc) - timedelta(minutes=5)))
    listed = client.get("/runs", headers=ALICE).json()
    assert [r["run_id"] for r in listed] == [second, first]  # newest first, Bob's and the old one hidden
    assert listed[0]["status"] == "done" and listed[0]["title"] == sample_job.title
    created, expires = (datetime.fromisoformat(listed[1][k]) for k in ("created_at", "expires_at"))
    assert expires - created == timedelta(hours=12)
    assert client.get("/runs").status_code == 401


def test_usage_shows_the_runs_left_today(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")] * 2),
                        runs_per_user_per_day=3, runs_per_day=2)
    assert client.get("/usage", headers=ALICE).json() == {"runs_left": 2, "runs_per_day": 3}
    start(client)
    assert client.get("/usage", headers=ALICE).json()["runs_left"] == 1
    start(client, headers=BOB)  # the service's limit is lower than Alice's own now
    assert client.get("/usage", headers=ALICE).json()["runs_left"] == 0
    assert client.get("/usage").status_code == 401


def test_all_users_together_have_a_daily_run_limit(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")] * 2), runs_per_day=2)
    assert start(client).status_code == 202 and start(client, headers=BOB).status_code == 202
    r = start(client, headers=bearer("user_carol"))
    assert r.status_code == 429 and "service has reached its daily limit" in r.json()["detail"]


def test_requests_are_rate_limited_per_user(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job), requests_per_minute=2)
    url = "/runs/" + "0" * 32
    assert [client.get(url, headers=ALICE).status_code for _ in range(3)] == [404, 404, 429]
    assert int(client.get(url, headers=ALICE).headers["retry-after"]) > 0
    assert client.get(url, headers=BOB).status_code == 404


def test_requests_are_rate_limited_per_ip_before_the_token_is_checked(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job), requests_per_minute_per_ip=2)
    url, forged = "/runs/" + "0" * 32, {"Authorization": "Bearer forged"}
    assert [client.get(url, headers=forged).status_code for _ in range(3)] == [401, 401, 429]
    r = client.get(url, headers=ALICE)  # same address, so a valid token doesn't help
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert client.get("/health").status_code == 200


def test_malformed_run_ids_are_not_found(paused_client):
    client, _ = paused_client
    assert client.get("/runs/' OR 1=1 --", headers=ALICE).status_code == 404


def test_other_requests_have_a_small_body_limit(paused_client):
    client, run_id = paused_client
    big = {"decisions": {f"rw{i}": True for i in range(10_000)}}  # well over 64 KB
    r = client.post(f"/runs/{run_id}/decisions", json=big, headers=ALICE)
    assert r.status_code == 413


def test_only_our_frontend_may_call_from_a_browser(sample_resume, sample_job, client_for):
    client = client_for(fake_llm(sample_resume, sample_job))
    preflight = {"Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "authorization"}
    ok_ = client.options("/runs", headers={"Origin": ORIGIN, **preflight})
    assert ok_.headers["access-control-allow-origin"] == ORIGIN
    evil = client.options("/runs", headers={"Origin": "https://evil.example", **preflight})
    assert "access-control-allow-origin" not in evil.headers


# Operations: health checks and logs

def test_health_needs_no_login(client_for):
    client = client_for(FakeLLMClient({}))
    assert client.get("/health").json() == {"status": "ok"}


def test_ready_answers_only_while_the_database_does(client_for, store, monkeypatch):
    client = client_for(FakeLLMClient({}))
    assert client.get("/ready").status_code == 200

    def down():
        raise ConnectionError("database unreachable")
    monkeypatch.setattr(store, "ping", down)
    assert client.get("/ready").status_code == 503


def test_every_response_has_its_own_request_id(client_for):
    client = client_for(FakeLLMClient({}))
    first, second = client.get("/health"), client.get("/runs/abc")  # a success and a 401
    ids = first.headers["x-request-id"], second.headers["x-request-id"]
    assert all(len(i) == 32 for i in ids) and ids[0] != ids[1]


def test_a_client_cannot_choose_its_request_id(client_for):
    client = client_for(FakeLLMClient({}))
    assert client.get("/health", headers={"X-Request-ID": "fake"}).headers["x-request-id"] != "fake"


def test_each_request_is_logged_once_without_its_token(sample_resume, sample_job, client_for,
                                                      json_logs):
    client = client_for(fake_llm(sample_resume, sample_job))
    response = start(client)
    (line,) = [entry for entry in json_logs if entry["logger"] == "access"]
    assert line["method"] == "POST" and line["path"] == "/runs" and line["status"] == 202
    assert line["user"] == "user_alice" and isinstance(line["duration_ms"], int)
    assert line["request_id"] == response.headers["x-request-id"]
    token = ALICE["Authorization"].removeprefix("Bearer ")
    assert token not in json.dumps(json_logs)


def test_health_probes_are_not_logged(client_for, json_logs):
    client = client_for(FakeLLMClient({}))
    client.get("/health"), client.get("/ready")
    assert [entry for entry in json_logs if entry["logger"] == "access"] == []


def test_a_failed_run_is_logged_with_its_run_id(client_for, json_logs):
    client = client_for(FakeLLMClient({}))  # every agent call raises KeyError
    run_id = start(client).json()["run_id"]
    (line,) = [entry for entry in json_logs if entry["message"] == "run failed"]
    assert line["run_id"] == run_id and "KeyError" in line["exception"]


# ---- hardening ----
def test_docs_are_served_only_in_dev_mode(sample_resume, sample_job, client_for):
    llm = fake_llm(sample_resume, sample_job)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client_for(llm).get(path).status_code == 404
        assert client_for(llm, dev_mode=True).get(path).status_code == 200


def test_responses_are_not_cached_or_sniffed(paused_client):
    client, run_id = paused_client
    for r in (client.get(f"/runs/{run_id}", headers=ALICE), client.get("/runs")):  # also a 401
        assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("value", ["²", "-1", "9" * 30, "1; DROP", "٣"])
def test_a_malformed_last_event_id_starts_from_the_beginning(paused_client, value):
    client, run_id = paused_client
    r = client.get(f"/runs/{run_id}/events", headers=ALICE | {"Last-Event-ID": value.encode()})
    assert r.status_code == 200 and "id: 0" in r.text


def test_open_streams_are_limited_per_user_and_freed_when_they_end(sample_resume, sample_job,
                                                                   monkeypatch, client_for):
    monkeypatch.setattr(api, "EVENT_CHECK_SECONDS", 0.01)
    monkeypatch.setattr(api, "STREAMS_PER_USER", 1)
    executor = Deferred()
    client = client_for(fake_llm(sample_resume, sample_job, critic=[ok("rw0")]), executor)
    run_id = start(client).json()["run_id"]
    streams = client.app.state.streams
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(stream, client, run_id)
        for _ in range(500):
            if streams._open:
                break
            threading.Event().wait(0.01)
        assert client.get(f"/runs/{run_id}/events", headers=ALICE).status_code == 429
        executor.drain()  # the run ends, so the first stream does
        assert first.result(10)[-1][2]["status"] == "done"
    assert streams._open == {} and stream(client, run_id)[-1][2]["status"] == "done"


def test_a_stream_closes_after_its_time_limit(sample_resume, sample_job, monkeypatch, client_for):
    monkeypatch.setattr(api, "EVENT_CHECK_SECONDS", 0.01)
    monkeypatch.setattr(api, "MAX_STREAM_SECONDS", 0.05)
    client = client_for(fake_llm(sample_resume, sample_job), Deferred())  # never runs
    run_id = start(client).json()["run_id"]
    assert stream(client, run_id) == [] and client.app.state.streams._open == {}
