"""The pipeline graph, run end to end against FakeLLMClient."""
import pymupdf
import pytest

from backend.graph.pipeline import PipelineContext, build_graph
from backend.llm.client import FakeLLMClient
from backend.schemas import Evidence, GapAnalysis, RequirementVerdict
from backend.schemas.rewrite_result import DraftRewrite, RewriteDraft

JOB_TEXT = ("We are hiring an ML Engineer to build PyTorch models, write SQL, "
            "and communicate results to the team. Docker is a plus. " * 3)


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


@pytest.fixture
def llm(sample_resume, sample_job):
    return FakeLLMClient({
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
            new_text="Wrote SQL reports for the analytics team")]),
    })


def test_graph_runs_every_agent_and_fills_the_state(llm):
    state = build_graph().invoke(
        {"resume_source": _pdf("Test User\nPython, SQL"), "job_description": JOB_TEXT},
        context=PipelineContext(llm=llm))

    assert sorted(llm.calls[:2]) == ["job_analyst", "resume_parser"]  # parallel: any order
    assert llm.calls[2:] == ["gap_analyzer", "rewriter"]
    assert state["resume"].experience[1].bullet_points[0].id == "exp1-b0"
    assert state["job"].must_have_skills[1].id == "must_hard1"
    assert state["gap"].matched_bullet_points
    assert [rb.source_bullet_ids for rb in state["rewrites"].all_rewrites()] == [["exp1-b0"]]
