"""RunManager durability: recovery after a crash, and the retention cleanup."""
from datetime import datetime, timedelta, timezone

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from backend.agents.critic import MAX_PASSES
from backend.api.runs import LOST_ERROR, RunManager
from backend.graph.pipeline import build_graph, checkpoint_serde
from backend.llm.client import FakeLLMClient
from test_api import Inline
from test_graph import JOB_TEXT, _pdf, bad, fake_llm, ok, rev

NODES = ["gap_analyzer", "rewriter", "critic", "finalize", "confirm", "assemble"]


class Crash(BaseException):
    """The process dying: not an Exception, so the run's error handling never sees it."""


class CrashAtRewriter(FakeLLMClient):
    def call(self, agent_name, *args, **kwargs):
        if agent_name == "rewriter":
            raise Crash
        return super().call(agent_name, *args, **kwargs)


def paused_llm(sample_resume, sample_job):
    return fake_llm(sample_resume, sample_job, critic=[bad("rw0", "SQL")] * MAX_PASSES,
                    revise=[rev("Wrote SQL reports now"), rev("Wrote SQL reports for the team")])


@pytest.fixture
def server(store):
    """server(llm) is one server process; servers made in a test share the database."""
    saver = InMemorySaver(serde=checkpoint_serde())
    return lambda llm: RunManager(build_graph(checkpointer=saver), store, lambda: llm, Inline())


def start(runs):
    return runs.start("alice", _pdf("Test User\nPython, SQL"), JOB_TEXT).id


def nodes(runs, run_id):
    return [e["node"] for _, e in runs.store.events_from(run_id, 0)]


def test_recover_continues_a_run_cut_off_mid_way(server, sample_resume, sample_job):
    crashing = fake_llm(sample_resume, sample_job, cls=CrashAtRewriter)
    with pytest.raises(Crash):
        start(server(crashing))
    (run,) = server(crashing).store.unfinished()

    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")])
    restarted = server(llm)
    restarted.recover()
    assert restarted.store.get(run.id).status == "done"
    assert llm.calls == ["rewriter", "critic"]  # parser, job analyst, gap analyzer weren't rerun
    assert nodes(restarted, run.id)[2:] == NODES  # each node's event once


def test_recover_applies_an_answer_saved_before_the_crash(server, sample_resume, sample_job):
    runs = server(paused_llm(sample_resume, sample_job))
    run_id = start(runs)
    runs.store.claim_for_answer(run_id, {"rw0": True})  # claimed, then the process died
    restarted = server(FakeLLMClient({}))
    restarted.recover()
    assert restarted.store.get(run_id).status == "done"
    bullet = restarted.assembled(run_id).resume.experience[1].bullet_points[0].text
    assert bullet == "Wrote SQL reports for the team"


@pytest.mark.parametrize("paused", [True, False])
def test_recover_fixes_a_status_lost_after_the_graph_stopped(server, sample_resume, sample_job,
                                                             paused):
    llm = (paused_llm(sample_resume, sample_job) if paused
           else fake_llm(sample_resume, sample_job, critic=[ok("rw0")]))
    runs = server(llm)
    run_id = start(runs)
    runs.store.set_status(run_id, "running")  # the status write never happened
    restarted = server(FakeLLMClient({}))  # any LLM call would fail
    restarted.recover()
    assert restarted.store.get(run_id).status == ("awaiting_confirmation" if paused else "done")


def test_recover_fails_a_run_that_never_reached_a_checkpoint(server):
    runs = server(FakeLLMClient({}))
    run = runs.store.create("alice")  # created, then the process died before the graph started
    runs.recover()
    assert runs.store.get(run.id).status == "failed" and runs.store.get(run.id).error == LOST_ERROR


def test_cleanup_deletes_expired_runs_with_their_checkpoints(server, sample_resume, sample_job):
    runs = server(paused_llm(sample_resume, sample_job))
    run_id = start(runs)
    assert runs.cleanup(timedelta(hours=12)) == 0  # still fresh
    later = datetime.now(timezone.utc) + timedelta(hours=13)
    assert runs.cleanup(timedelta(hours=12), now=later) == 1
    assert runs.store.get(run_id) is None and runs.store.events_from(run_id, 0) == []
    assert runs.graph.get_state({"configurable": {"thread_id": run_id}}).values == {}
