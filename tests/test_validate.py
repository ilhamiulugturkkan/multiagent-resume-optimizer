import pytest
from backend.schemas import (
    Evidence, GapAnalysis, RequirementVerdict, RewriteResult, RewrittenBullet,
)
from backend.schemas.assign_ids import (
    assign_resume_ids, assign_job_ids, assign_rewrite_ids,
)
from backend.schemas.validate import (
    check_gap_analysis, check_resume_unique_ids, check_rewrite, unjudged_requirement_ids,
)


@pytest.fixture
def ready(sample_resume, sample_job):
    """Resume and job with ids assigned."""
    return assign_resume_ids(sample_resume), assign_job_ids(sample_job)


def make_rewrite(*bullets: RewrittenBullet) -> RewriteResult:
    return assign_rewrite_ids(RewriteResult(rewritten_bullets=list(bullets)))


# check_resume_unique_ids
def test_valid_resume_has_no_problems(sample_resume):
    assert check_resume_unique_ids(assign_resume_ids(sample_resume)) == []


def test_unassigned_ids_are_flagged(sample_resume):
    assert check_resume_unique_ids(sample_resume) != []


def test_duplicate_ids_are_flagged(sample_resume):
    assign_resume_ids(sample_resume)
    sample_resume.skills[1].id = sample_resume.skills[0].id
    assert "duplicate resume ids" in check_resume_unique_ids(sample_resume)


# check_rewrite
def test_valid_rewrite_passes(ready):
    resume, job = ready
    rewrite = make_rewrite(RewrittenBullet(
        source_bullet_ids=["exp0-b0"], new_text="x", targets=["must_hard0"]))
    assert check_rewrite(rewrite, resume, job) == []


def test_check_rewrite_catches_fake_source(ready):
    resume, job = ready
    rewrite = make_rewrite(RewrittenBullet(
        source_bullet_ids=["exp9-b4"], new_text="x"))
    problems = check_rewrite(rewrite, resume, job)
    assert any("exp9-b4" in p for p in problems)


def test_check_rewrite_catches_fake_target(ready):
    resume, job = ready
    rewrite = make_rewrite(RewrittenBullet(
        source_bullet_ids=["exp0-b0"], new_text="x", targets=["must_hard9"]))
    problems = check_rewrite(rewrite, resume, job)
    assert any("must_hard9" in p for p in problems)


def test_check_rewrite_catches_duplicate_rewrite_ids(ready):
    resume, job = ready
    rewrite = make_rewrite(
        RewrittenBullet(source_bullet_ids=["exp0-b0"], new_text="a"),
        RewrittenBullet(source_bullet_ids=["exp0-b1"], new_text="b"),
    )
    rewrite.rewritten_bullets[1].id = rewrite.rewritten_bullets[0].id
    assert "duplicate rewrite ids" in check_rewrite(rewrite, resume, job)


def test_check_rewrite_flags_unassigned_ids(sample_resume, sample_job):
    # assign_resume_ids deliberately not called, so every id is ""
    rewrite = make_rewrite(RewrittenBullet(source_bullet_ids=[""], new_text="x"))
    assert check_rewrite(rewrite, sample_resume, sample_job) != []


def test_check_rewrite_reports_each_bad_bullet(ready):
    resume, job = ready
    rewrite = make_rewrite(
        RewrittenBullet(source_bullet_ids=["nope1"], new_text="a"),
        RewrittenBullet(source_bullet_ids=["nope2"], new_text="b"),
    )
    assert len(check_rewrite(rewrite, resume, job)) == 2


def test_unassigned_entry_ids_are_flagged(sample_resume):
    assign_resume_ids(sample_resume)
    sample_resume.experience[0].id = ""
    assert check_resume_unique_ids(sample_resume) != []


def test_rewrite_cannot_cite_an_entry(ready):
    resume, job = ready
    rewrite = make_rewrite(RewrittenBullet(source_bullet_ids=["exp0"], new_text="x"))
    assert any("exp0" in p for p in check_rewrite(rewrite, resume, job))


# check_gap_analysis
def verdict(rid, status, *sources):
    return RequirementVerdict(requirement_id=rid, status=status,
                              evidence=[Evidence(source_id=s, explanation="e") for s in sources])


def test_valid_gap_analysis_passes(ready):
    resume, job = ready
    analysis = GapAnalysis(verdicts=[
        verdict("must_hard0", "matched", "exp0-b0", "exp0"),   # bullet and entry ids
        verdict("must_hard1", "weak", "skill1"),
        verdict("must_soft2", "missing"),
    ])
    assert check_gap_analysis(analysis, resume, job) == []


@pytest.mark.parametrize("bad, expected", [
    (verdict("must_hard9", "missing"), "unknown requirement id"),
    (verdict("must_hard0", "matched", "exp9-b9"), "unknown evidence ids"),
    (verdict("must_hard0", "matched", "must_hard1"), "unknown evidence ids"),
    (verdict("must_hard0", "matched"), "without evidence"),
    (verdict("must_hard0", "weak"), "without evidence"),
    (verdict("must_hard0", "missing", "exp0-b0"), "missing but cites evidence"),
])
def test_gap_analysis_problems(ready, bad, expected):
    resume, job = ready
    problems = check_gap_analysis(GapAnalysis(verdicts=[bad]), resume, job)
    assert any(expected in p for p in problems)


def test_duplicate_verdicts_are_flagged(ready):
    resume, job = ready
    analysis = GapAnalysis(verdicts=[verdict("nice0", "missing"), verdict("nice0", "missing")])
    assert "nice0: more than one verdict" in check_gap_analysis(analysis, resume, job)


def test_unjudged_requirements_in_posting_order(ready):
    _, job = ready
    analysis = GapAnalysis(verdicts=[verdict("must_hard1", "missing")])
    assert unjudged_requirement_ids(analysis, job) == ["must_hard0", "must_soft2", "nice0"]



def test_check_rewrite_covers_pending_rewrites(ready):
    from backend.schemas import PendingRewrite
    resume, job = ready
    rewrite = RewriteResult(
        rewritten_bullets=[RewrittenBullet(source_bullet_ids=["exp0-b0"], new_text="a")],
        needs_confirmation=[PendingRewrite(rewrite=RewrittenBullet(
            source_bullet_ids=["exp9-b9"], new_text="b", targets=["must_hard9"]))])
    assign_rewrite_ids(rewrite)
    problems = check_rewrite(rewrite, resume, job)
    assert any("exp9-b9" in p for p in problems) and any("must_hard9" in p for p in problems)
