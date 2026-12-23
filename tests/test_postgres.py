"""Against real Postgres: runs survive a server restart. Every connection is closed in between,
so only what was written to the database carries over.

Run with: TEST_DATABASE_URL=postgresql://resume:resume@localhost:5432/resume_test pytest
"""
import os

import psycopg
import pytest
from sqlalchemy import make_url

from backend.api.app import build_manager
from backend.api.migrate import grant_app_access, migrate as migrate_all
from backend.llm.client import FakeLLMClient
from test_api import Inline
from test_graph import fake_llm, ok
from test_migrations import schema_diff
from backend.api.store import daily_usage
from test_runs import CrashAtRewriter, Crash, check_quotas, nodes, NODES, paused_llm, start

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set TEST_DATABASE_URL to run against Postgres")


APP_USER = "resume_app_test"
# The servers below connect as the app's restricted user, so every test also checks its rights
APP_URL = URL and make_url(URL).set(username=APP_USER, password="app-pw").render_as_string(hide_password=False)


@pytest.fixture(scope="module", autouse=True)
def migrated():
    migrate_all(URL)  # what runs before the app in production: ours and LangGraph's tables
    grant_app_access(URL, APP_USER, "first-pw")
    grant_app_access(URL, APP_USER, "app-pw")  # every deploy runs it; this one changes the password
    yield
    with psycopg.connect(URL) as c:
        c.execute(f"DROP OWNED BY {APP_USER}")
        c.execute(f"DROP ROLE {APP_USER}")


@pytest.mark.parametrize("statement", [
    "CREATE TABLE evil (x int)", "DROP TABLE runs", "ALTER TABLE runs ADD COLUMN x int", "TRUNCATE runs",
    "SELECT * FROM alembic_version", "DELETE FROM checkpoint_migrations", "CREATE ROLE evil",
])
def test_the_app_user_can_only_use_its_rows(statement):
    with psycopg.connect(APP_URL) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute(statement)


def test_the_app_user_cannot_be_the_owner():
    with pytest.raises(ValueError):
        grant_app_access(URL, make_url(URL).username, "x")


@pytest.fixture
def server():
    """server(llm) starts a server process; each is closed at the end of the test."""
    closers = []

    def make(llm):
        runs, close = build_manager(APP_URL)
        runs.llm_factory, runs.executor = (lambda: llm), Inline()
        closers.append(close)
        return runs
    yield make
    for close in closers:
        close()


def test_migrations_match_the_code_on_postgres():
    assert schema_diff(URL) == []


def test_migrating_twice_changes_nothing():
    migrate_all(URL)  # every deploy runs it, whether or not anything changed
    assert schema_diff(URL) == []


def test_a_paused_run_survives_a_restart(server, sample_resume, sample_job):
    before = server(paused_llm(sample_resume, sample_job))
    run_id = start(before)
    assert before.store.get(run_id).status == "awaiting_confirmation"

    after = server(fake_llm(sample_resume, sample_job))  # the new process: nothing in memory
    after.recover()
    assert [p["rewrite_id"] for p in after.pending(run_id)] == ["rw0"]
    assert after.decide(run_id, {"rw0": True})
    assert after.store.get(run_id).status == "done"
    assert after.assembled(run_id).resume.experience[1].bullet_points[0].text == \
        "Wrote SQL reports for the team"


def test_a_crashed_run_continues_after_a_restart(server, sample_resume, sample_job):
    crashing = server(fake_llm(sample_resume, sample_job, cls=CrashAtRewriter))
    with pytest.raises(Crash):
        start(crashing)
    (run,) = [r for r in crashing.store.unfinished() if r.owner == "alice"]

    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")])
    after = server(llm)
    after.recover()
    assert after.store.get(run.id).status == "done"
    assert llm.calls == ["rewriter", "critic", "gap_analyzer"]
    assert nodes(after, run.id)[2:] == NODES


def test_delete_removes_the_checkpoints_from_postgres(server, sample_resume, sample_job):
    runs = server(paused_llm(sample_resume, sample_job))
    run_id = start(runs)
    assert runs.delete(runs.store.get(run_id))
    assert runs.graph.get_state({"configurable": {"thread_id": run_id}}).values == {}


def test_quotas_on_postgres(server):
    runs = server(FakeLLMClient({}))
    with runs.store.engine.begin() as c:  # a clean slate: counts from earlier test runs persist
        c.execute(daily_usage.delete())
    check_quotas(runs.store)
