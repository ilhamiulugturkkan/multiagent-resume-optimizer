import pytest
from pydantic import ValidationError
from backend.schemas import (
    Resume, ContactInfo, JobPosting, GapReport, CompareBulletPoint,
    RewriteResult, RewrittenBullet, CritiqueReport, CritiqueIssue,
)


# Resume
def test_resume_valid_minimal():
    r = Resume(name="X", contact_info=ContactInfo())
    assert r.experience == [] and r.summary is None


def test_resume_invalid_missing_name():
    with pytest.raises(ValidationError):
        Resume(contact_info=ContactInfo())


# JobPosting
def test_job_valid_minimal():
    j = JobPosting(title="T", company="C")
    assert j.must_have_skills == []


def test_job_invalid_missing_title():
    with pytest.raises(ValidationError):
        JobPosting(company="C")


# GapReport
@pytest.mark.parametrize("score", [0, 50, 100])
def test_gap_report_valid_scores(score):
    assert GapReport(match_score=score).match_score == score


@pytest.mark.parametrize("score", [-1, 101])
def test_gap_report_invalid_scores(score):
    with pytest.raises(ValidationError):
        GapReport(match_score=score)


def test_gap_report_with_items():
    g = GapReport(
        match_score=70,
        matched_bullet_points=[CompareBulletPoint(
            source_id="exp0-b0",
            requirement_id="must0",
            evidence="Uses the same tool.",
        )],
        missing_requirement_ids=["must1"],
    )
    assert g.missing_requirement_ids == ["must1"]


# RewriteResult
def test_rewrite_valid():
    rb = RewrittenBullet(source_bullet_ids=["exp0-b0"], new_text="x")
    assert RewriteResult(rewritten_bullets=[rb]).rewritten_bullets[0].targets == []


def test_rewrite_requires_source():
    with pytest.raises(ValidationError):
        RewrittenBullet(source_bullet_ids=[], new_text="x")


def test_rewrite_missing_source_field():
    with pytest.raises(ValidationError):
        RewrittenBullet(new_text="x")


# Critique and CritiqueReport
def _issue(type_="fabrication"):
    return CritiqueIssue(words="by 40%", type=type_, suggested_fix="Remove 40%.")


def test_critique_fields_are_all_required_for_the_model():
    from backend.schemas import RewriteVerdict
    assert set(RewriteVerdict.model_json_schema()["required"]) == {
        "rewrite_id", "reason", "issues"}
    assert set(CritiqueIssue.model_json_schema()["required"]) == {
        "words", "type", "suggested_fix"}


def test_critique_invalid_issue_type():
    with pytest.raises(ValidationError):
        _issue("clarity")


def test_report_verdict_is_derived():
    from backend.schemas import RewriteVerdict
    assert CritiqueReport().verdict == "pass"
    flagged = RewriteVerdict(rewrite_id="rw0", reason="r", issues=[_issue()])
    assert CritiqueReport(flagged=[flagged]).verdict == "revise"
    assert CritiqueReport(unjudged_ids=["rw1"]).verdict == "revise"


def test_pending_rewrite_carries_critic_issues():
    from backend.schemas import PendingRewrite
    rb = RewrittenBullet(source_bullet_ids=["exp0-b0"], new_text="x")
    assert PendingRewrite(rewrite=rb).critic_issues == []
    p = PendingRewrite(rewrite=rb, critic_issues=[_issue("embellishment")])
    assert p.critic_issues[0].type == "embellishment"

def test_draft_rewrite_fields_are_all_required_for_the_model():
    # A default would make a field optional in the JSON schema; the model then omits it.
    from backend.schemas import DraftRewrite
    assert set(DraftRewrite.model_json_schema()["required"]) == {
        "source_bullet_ids", "targets", "new_text"}


def test_draft_rewrite_requires_a_source():
    from backend.schemas import DraftRewrite
    with pytest.raises(ValidationError):
        DraftRewrite(source_bullet_ids=[], targets=[], new_text="x")


def test_rewrite_result_lists_accepted_then_pending():
    from backend.schemas import PendingRewrite
    a = RewrittenBullet(source_bullet_ids=["exp0-b0"], new_text="a")
    b = RewrittenBullet(source_bullet_ids=["exp0-b1"], new_text="b")
    result = RewriteResult(rewritten_bullets=[a], needs_confirmation=[
        PendingRewrite(rewrite=b, new_terms=["Kubernetes"])])
    assert result.all_rewrites() == [a, b]
    assert RewriteResult(rewritten_bullets=[]).needs_confirmation == []


def test_revised_rewrite_fields_are_all_required_for_the_model():
    from backend.schemas import RevisedRewrite
    assert set(RevisedRewrite.model_json_schema()["required"]) == {"rewrite_id", "new_text"}
