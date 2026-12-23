"""The pipeline graph, run end to end against FakeLLMClient."""
import pymupdf
import pytest

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from backend.agents.critic import MAX_PASSES
from backend.assembly.report import run_report
from backend.graph.pipeline import PipelineContext, build_graph, checkpoint_serde
from backend.llm.client import FakeLLMClient
from backend.schemas import (
    Critique, CritiqueIssue, Evidence, GapAnalysis, RequirementVerdict, RevisedRewrite,
    RevisionDraft, RewriteVerdict,
)
from backend.schemas.rewrite_result import DraftRewrite, RewriteDraft

JOB_TEXT = ("We are hiring an ML Engineer to build PyTorch models, write SQL, "
            "and communicate results to the team. Docker is a plus. " * 3)
UPSTREAM = ["gap_analyzer", "rewriter"]  # after the parallel parser and job analyst


def _pdf(text: str) -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def v(rid, status, *sources):
    return RequirementVerdict(
        requirement_id=rid, status=status,
        evidence=[Evidence(source_id=s, explanation=f"{s} supports {rid}") for s in sources])


def ok(rid):
    return Critique(verdicts=[RewriteVerdict(rewrite_id=rid, reason="Same facts.", issues=[])])


def bad(rid, words):
    return Critique(verdicts=[RewriteVerdict(rewrite_id=rid, reason="r", issues=[
        CritiqueIssue(words=words, type="fabrication", suggested_fix="f")])])


def rev(text=None):
    return RevisionDraft(revisions=[RevisedRewrite(rewrite_id="rw0", new_text=text)] if text else [])


def fake_llm(sample_resume, sample_job, critic=(), revise=(), cls=FakeLLMClient):
    return cls({
        "resume_parser": sample_resume,
        "job_analyst": sample_job,
        "gap_analyzer": GapAnalysis(verdicts=[
            v("must_hard0", "missing"),
            v("must_hard1", "matched", "exp1-b0", "skill1"),
            v("must_soft2", "weak", "exp0-b0"),
            v("nice0", "missing"),
        ]),
        "rewriter": RewriteDraft(rewrites=[DraftRewrite(
            source_bullet_ids=["exp1-b0"], targets=["must_hard1"],
            new_text="Wrote SQL reports for the finance team")]),
        "critic": list(critic),
        "rewriter_revise": list(revise),
    })


def inputs():
    return {"resume_source": _pdf("Test User\nPython, SQL"), "job_description": JOB_TEXT}


def run(sample_resume, sample_job, critic=(), revise=()):
    """Runs until the end or the confirm pause; a run that may pause needs a checkpointer."""
    llm = fake_llm(sample_resume, sample_job, critic, revise)
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    config = {"configurable": {"thread_id": "t"}}
    return graph.invoke(inputs(), config, context=PipelineContext(llm=llm)), llm


@pytest.fixture
def pipeline(sample_resume, sample_job):
    return lambda **kw: run(sample_resume, sample_job, **kw)


def test_graph_runs_every_agent_and_fills_the_state(pipeline):
    state, llm = pipeline(critic=[ok("rw0")])
    assert sorted(llm.calls[:2]) == ["job_analyst", "resume_parser"]  # parallel: any order
    assert llm.calls[2:] == [*UPSTREAM, "critic", "gap_analyzer"]  # last: the final resume rescored
    assert state["resume"].experience[1].bullet_points[0].id == "exp1-b0"
    assert state["job"].must_have_skills[1].id == "must_hard1"
    assert state["gap"].matched_bullet_points
    assert [rb.id for rb in state["rewrites"].rewritten_bullets] == ["rw0"]
    assert state["passes"] == 1 and len(state["reports"]) == 1


def test_flagged_rewrite_is_revised_and_reviewed_again(pipeline):
    state, llm = pipeline(critic=[bad("rw0", "for the finance team"), ok("rw0")],
                          revise=[rev("Wrote SQL reports")])
    assert llm.calls[2:] == [*UPSTREAM, "critic", "rewriter_revise", "critic", "gap_analyzer"]
    assert state["rewrites"].rewritten_bullets[0].new_text == "Wrote SQL reports"
    assert [r.verdict for r in state["reports"]] == ["revise", "pass"]  # reducer kept both


def test_still_flagged_after_last_pass_needs_confirmation(pipeline):
    state, llm = pipeline(critic=[bad("rw0", "SQL")] * MAX_PASSES,
                          revise=[rev("Wrote SQL reports now"), rev("Wrote SQL reports")])
    assert llm.calls.count("critic") == MAX_PASSES
    (p,) = state["rewrites"].needs_confirmation
    assert p.rewrite.id == "rw0" and p.critic_issues[0].words == "SQL"
    assert state["rewrites"].rewritten_bullets == []


def test_given_up_rewrite_is_withdrawn(pipeline):
    state, llm = pipeline(critic=[bad("rw0", "for the finance team")], revise=[rev()])
    # 2nd pass: nothing to review; nothing applied, so no rescore either
    assert llm.calls[2:] == [*UPSTREAM, "critic", "rewriter_revise"]
    assert state["rewrites"].all_rewrites() == [] and state["withdrawn"] == ["rw0"]
    (r,) = state["refused"]  # kept for the report, with the critic's reason
    assert r["new_text"] == "Wrote SQL reports for the finance team" and r["issues"][0]["words"] == "for the finance team"
    assert state["gap_final"] == state["gap"]


# ---- checkpointing ----
class CrashOnce(FakeLLMClient):
    """Fails the first critic call, like a server dying mid-run."""
    crashed = False

    def call(self, agent_name, *args, **kwargs):
        if agent_name == "critic" and not self.crashed:
            self.crashed = True
            self.calls.append("critic (crashed)")
            raise RuntimeError("server died")
        return super().call(agent_name, *args, **kwargs)


def test_resume_after_crash_skips_finished_nodes(sample_resume, sample_job):
    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")], cls=CrashOnce)
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    config = {"configurable": {"thread_id": "run-1"}}
    ctx = PipelineContext(llm=llm)

    with pytest.raises(RuntimeError):
        graph.invoke(inputs(), config, context=ctx)
    assert graph.get_state(config).next == ("review",)  # stopped inside the review subgraph

    state = graph.invoke(None, config, context=ctx)  # None: no new input, continue
    assert llm.calls[2:] == [*UPSTREAM, "critic (crashed)", "critic", "gap_analyzer"]  # nothing upstream re-ran
    assert [rb.id for rb in state["rewrites"].rewritten_bullets] == ["rw0"]


def test_state_history_has_one_checkpoint_per_superstep(sample_resume, sample_job):
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    config = {"configurable": {"thread_id": "run-1"}}
    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")])
    graph.invoke(inputs(), config, context=PipelineContext(llm=llm))

    nexts = [tuple(sorted(snap.next)) for snap in graph.get_state_history(config)][::-1]
    assert nexts == [("__start__",), ("job_analyst", "parser"), ("gap_analyzer",),
                     ("rewriter",), ("review",), ("confirm",), ("assemble",), ("rescore",), ()]  # subgraph = one step


def test_threads_are_separate_runs(sample_resume, sample_job):
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")])
    graph.invoke(inputs(), {"configurable": {"thread_id": "a"}}, context=PipelineContext(llm=llm))
    assert graph.get_state({"configurable": {"thread_id": "b"}}).values == {}


def test_checkpoint_restores_our_types_without_warnings(sample_resume, sample_job, caplog):
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    config = {"configurable": {"thread_id": "run-1"}}
    llm = fake_llm(sample_resume, sample_job, critic=[bad("rw0", "SQL")] * MAX_PASSES,
                   revise=[rev("Wrote SQL reports now"), rev("Wrote SQL reports")])
    ctx = PipelineContext(llm=llm)
    graph.invoke(inputs(), config, context=ctx)  # pauses at confirm
    graph.invoke(Command(resume={"decisions": {"rw0": True}}), config, context=ctx)  # to the end
    values = graph.get_state(config).values  # loaded back from the checkpoint
    assert type(values["rewrites"]).__name__ == "RewriteResult"
    assert type(values["reports"][0]).__name__ == "CritiqueReport"
    assert type(values["assembled"]).__name__ == "AssembledResume"
    assert "unregistered" not in caplog.text and "Blocked" not in caplog.text


# ---- confirmation ----
@pytest.fixture
def paused(sample_resume, sample_job):
    """A run paused at confirm: rw0 is still flagged after the last critic pass."""
    llm = fake_llm(sample_resume, sample_job, critic=[bad("rw0", "SQL")] * MAX_PASSES,
                   revise=[rev("Wrote SQL reports now"), rev("Wrote SQL reports for the team")])
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    config = {"configurable": {"thread_id": "t"}}
    ctx = PipelineContext(llm=llm)
    out = graph.invoke(inputs(), config, context=ctx)
    resume = lambda answer: graph.invoke(Command(resume=answer), config, context=ctx)
    return out, graph, config, llm, resume


def test_run_with_nothing_pending_does_not_pause(pipeline):
    state, _ = pipeline(critic=[ok("rw0")])
    assert "__interrupt__" not in state and "decisions" not in state


def test_pending_rewrite_pauses_the_run_with_what_the_user_needs(paused):
    out, graph, config, _, _ = paused
    assert graph.get_state(config).next == ("confirm",)
    (item,) = out["__interrupt__"][0].value["pending"]
    assert item == {"rewrite_id": "rw0", "new_text": "Wrote SQL reports for the team",
                    "sources": ["Wrote SQL reports"], "why": ['critic, fabrication: "SQL"']}


def test_approved_rewrite_is_accepted_and_only_the_final_score_calls_the_llm(paused):
    _, graph, config, llm, resume = paused
    calls = len(llm.calls)
    state = resume({"decisions": {"rw0": True}})
    assert llm.calls[calls:] == ["gap_analyzer"]
    assert state["asked"][0]["rewrite_id"] == "rw0"  # kept for the report
    assert [rb.id for rb in state["rewrites"].rewritten_bullets] == ["rw0"]
    assert state["rewrites"].needs_confirmation == [] and state["decisions"] == {"rw0": True}
    assert graph.get_state(config).next == ()


@pytest.mark.parametrize("answer", [
    {"decisions": {"rw0": False}}, {"decisions": {}}, {"decisions": {"rw0": "yes"}},
    {"decisions": "approve all"}, {"rw0": True}, "approve all",  # no envelope: not an answer
])
def test_rejected_or_unanswered_rewrite_is_removed(paused, answer):
    state = paused[4](answer)
    assert state["rewrites"].all_rewrites() == [] and state["decisions"] == {"rw0": False}


# ---- final assembly ----
def test_assembled_resume_has_confirmed_rewrites_in_place(paused):
    _, graph, config, _, resume = paused
    state = resume({"decisions": {"rw0": True}})
    a = state["assembled"]
    assert a.resume.experience[1].bullet_points[0].text == "Wrote SQL reports for the team"
    assert a.sections[0] == "summary" and set(a.sections) >= {"education", "experience", "skills"}
    assert type(graph.get_state(config).values["assembled"]).__name__ == "AssembledResume"


def test_rejected_rewrite_leaves_the_original_bullet(paused):
    state = paused[4]({"decisions": {"rw0": False}})
    assert state["assembled"].resume.experience[1].bullet_points[0].text == "Wrote SQL reports"


def test_assembled_resume_is_reordered_for_the_job(pipeline):
    state, _ = pipeline(critic=[ok("rw0")])
    # gap: skill1 (SQL) matches a must-have, skill0 (Python) matches nothing
    assert [s.text for s in state["assembled"].resume.skills] == ["SQL", "Python"]


def test_token_meter_charges_each_critic_pass_only_what_it_added():
    from backend.graph.progress import TokenMeter
    from backend.llm.client import FakeLLMClient
    llm = FakeLLMClient({"critic": ok("rw0")}, tokens_per_call=(100, 10))
    meter = TokenMeter(llm)
    llm.call("critic", "", "", None)
    assert meter.take("critic") == {"input": 100, "output": 10, "cost_usd": 0.000015}
    llm.call("critic", "", "", None)
    assert meter.take("critic")["input"] == 100  # the second pass, not both
    assert meter.take("finalize") is None and meter.rest()["input"] == 0


# ---- final score ----
class RescoreFails(FakeLLMClient):
    def call(self, agent_name, *args, **kwargs):
        if agent_name == "gap_analyzer" and "gap_analyzer" in self.calls:
            raise RuntimeError("API down")
        return super().call(agent_name, *args, **kwargs)


def test_a_failed_final_score_does_not_lose_the_resume(sample_resume, sample_job):
    llm = fake_llm(sample_resume, sample_job, critic=[ok("rw0")], cls=RescoreFails)
    state = build_graph().invoke(inputs(), context=PipelineContext(llm=llm))
    assert state["assembled"].resume.experience[1].bullet_points[0].text == "Wrote SQL reports for the finance team"
    r = run_report(state)
    assert r["score_after"] is None and len(r["changes"]) == 1


# ---- end-of-run report ----

def test_auto_applied_rewrite_is_listed_with_the_requirement_it_targets(pipeline):
    state, _ = pipeline(critic=[ok("rw0")])
    r = run_report(state)
    (c,) = r["changes"]
    assert c["how"] == "auto" and c["after"] == "Wrote SQL reports for the finance team"
    assert c["before"] == ["Wrote SQL reports"] and len(c["for"]) == 1
    assert r["declined"] == [] and r["withdrawn"] == [] and r["dropped"] == 0


def test_scores_and_each_requirement_before_and_after(pipeline):
    state, _ = pipeline(critic=[ok("rw0")])
    r = run_report(state)
    assert r["score_before"] == state["gap"].match_score
    assert r["score_after"] == state["gap_final"].match_score
    by_status = {q["text"]: q["after"] for q in r["requirements"]}
    assert sorted(by_status.values()) == ["matched", "missing", "missing", "weak"]
    matched = next(q for q in r["requirements"] if q["after"] == "matched")
    assert matched["must"] and matched["why"]  # the evidence behind it
    assert all(q["why"] == [] for q in r["requirements"] if q["after"] == "missing")


def test_rewrite_the_critic_gave_up_on_is_withdrawn_with_its_reason(pipeline):
    state, _ = pipeline(critic=[bad("rw0", "for the finance team")], revise=[rev()])
    r = run_report(state)
    (w,) = r["withdrawn"]
    assert w["before"] == ["Wrote SQL reports"] and w["why"] == ['adds a fact: "for the finance team"']
    assert r["changes"] == [] and r["score_after"] == r["score_before"]  # nothing applied


def test_approved_rewrite_shows_as_approved(paused):
    r = run_report(paused[4]({"decisions": {"rw0": True}}))
    assert [c["how"] for c in r["changes"]] == ["approved"] and r["declined"] == []


def test_declined_rewrite_keeps_the_original_and_the_critic_reason(paused):
    r = run_report(paused[4]({"decisions": {"rw0": False}}))
    (d,) = r["declined"]
    assert d["before"] == ["Wrote SQL reports"] and d["rewrite"] == "Wrote SQL reports for the team"
    assert d["why"] and r["changes"] == []


def test_run_finished_before_the_rescore_step_has_no_after_score(pipeline):
    state, _ = pipeline(critic=[ok("rw0")])
    del state["gap_final"]
    assert run_report(state)["score_after"] is None
