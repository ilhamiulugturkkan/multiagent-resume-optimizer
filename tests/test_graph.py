"""The pipeline graph, run end to end against FakeLLMClient."""
import pymupdf
import pytest

from backend.agents.critic import MAX_PASSES
from backend.graph.pipeline import PipelineContext, build_graph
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


def run(sample_resume, sample_job, critic=(), revise=()):
    llm = FakeLLMClient({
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
    state = build_graph().invoke(
        {"resume_source": _pdf("Test User\nPython, SQL"), "job_description": JOB_TEXT},
        context=PipelineContext(llm=llm))
    return state, llm


@pytest.fixture
def pipeline(sample_resume, sample_job):
    return lambda **kw: run(sample_resume, sample_job, **kw)


def test_graph_runs_every_agent_and_fills_the_state(pipeline):
    state, llm = pipeline(critic=[ok("rw0")])
    assert sorted(llm.calls[:2]) == ["job_analyst", "resume_parser"]  # parallel: any order
    assert llm.calls[2:] == [*UPSTREAM, "critic"]
    assert state["resume"].experience[1].bullet_points[0].id == "exp1-b0"
    assert state["job"].must_have_skills[1].id == "must_hard1"
    assert state["gap"].matched_bullet_points
    assert [rb.id for rb in state["rewrites"].rewritten_bullets] == ["rw0"]
    assert state["passes"] == 1 and len(state["reports"]) == 1


def test_flagged_rewrite_is_revised_and_reviewed_again(pipeline):
    state, llm = pipeline(critic=[bad("rw0", "for the finance team"), ok("rw0")],
                          revise=[rev("Wrote SQL reports")])
    assert llm.calls[2:] == [*UPSTREAM, "critic", "rewriter_revise", "critic"]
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
    assert llm.calls[2:] == [*UPSTREAM, "critic", "rewriter_revise"]  # 2nd pass: nothing to review
    assert state["rewrites"].all_rewrites() == [] and state["withdrawn"] == ["rw0"]
