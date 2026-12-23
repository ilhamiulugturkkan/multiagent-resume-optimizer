"""RunManager durability: recovery after a crash, and the retention cleanup."""
from datetime import datetime, timedelta, timezone

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from backend.agents.critic import MAX_PASSES
from backend.api.runs import LOST_ERROR, MAX_RECOVERIES, REPEATED_ERROR, RunManager
from backend.graph.pipeline import build_graph, checkpoint_serde
from backend.llm.client import FakeLLMClient
from test_api import Inline
from test_graph import RescoreFails, JOB_TEXT, _pdf, bad, fake_llm, ok, rev

NODES = ["gap_analyzer", "rewriter", "critic", "finalize", "confirm", "assemble", "rescore"]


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
    assert llm.calls == ["rewriter", "critic", "gap_analyzer"]  # upstream not rerun; last: rescore
    assert nodes(restarted, run.id)[2:] == NODES  # each node's event once


def test_a_run_that_keeps_crashing_the_server_is_failed(server, sample_resume, sample_job):
    # e.g. a PDF that kills the process: each restart would resume it and die again
    crashing = fake_llm(sample_resume, sample_job, cls=CrashAtRewriter)
    with pytest.raises(Crash):
        start(server(crashing))
    (run,) = server(crashing).store.unfinished()
    for _ in range(MAX_RECOVERIES):
        with pytest.raises(Crash):
            server(fake_llm(sample_resume, sample_job, cls=CrashAtRewriter)).recover()
    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")])
    last = server(llm)
    last.recover()
    assert last.store.get(run.id).status == "failed"
    assert last.store.get(run.id).error == REPEATED_ERROR
    assert llm.calls == []  # not run again


def test_recover_applies_an_answer_saved_before_the_crash(server, sample_resume, sample_job):
    runs = server(paused_llm(sample_resume, sample_job))
    run_id = start(runs)
    runs.store.claim_for_answer(run_id, {"rw0": True})  # claimed, then the process died
    restarted = server(fake_llm(sample_resume, sample_job))  # the final rescore calls it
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


# ---- daily quotas ----
def check_quotas(store):
    take = lambda who, per_user=2, total=3: store.take_run_quota(who, per_user, total, day="2026-12-20")  # noqa: E731
    assert [take("alice"), take("alice"), take("alice")] == [None, None, "user"]
    assert take("bob") is None
    assert take("carol") == "all"  # 3 runs today in total
    assert take("carol", total=4) is None  # carol's refused try wasn't counted: this is her first
    assert take("carol", per_user=1, total=10) == "user"
    assert store.take_run_quota("alice", 2, 3, day="2026-12-21") is None  # a new day
    assert store.take_run_quota("dave", 0, 10, day="2026-12-20") == "user"  # limit 0: none


def test_quotas_count_per_user_and_in_total(store):
    check_quotas(store)


def test_cleanup_prunes_old_quota_days(store):
    store.take_run_quota("alice", 1, 10, day="2026-12-01")
    store.prune_usage("2026-12-18")
    assert store.take_run_quota("alice", 1, 10, day="2026-12-01") is None  # the count was gone


def test_the_token_ceiling_covers_the_whole_run_not_each_restart(server, sample_resume, sample_job):
    first = paused_llm(sample_resume, sample_job)
    first.tokens_per_call = (100, 10)
    runs = server(first)
    run_id = start(runs)
    used = runs.store.get(run_id)
    second = fake_llm(sample_resume, sample_job)
    server(second).decide(run_id, {"rw0": True})  # a new client, like after a restart
    assert second.tokens_used == used.input_tokens + used.output_tokens > 0


def test_a_run_finishes_when_only_the_final_score_fails(server, sample_resume, sample_job):
    runs = server(fake_llm(sample_resume, sample_job, critic=[ok("rw0")], cls=RescoreFails))
    run_id = start(runs)
    assert runs.store.get(run_id).status == "done"
    last = runs.store.events_from(run_id, 0)[-1][1]
    assert last["message"] == "final score unavailable" and "score" not in last["data"]
