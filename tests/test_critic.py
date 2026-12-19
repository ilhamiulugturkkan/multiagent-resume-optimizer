"""Tests for the critic's input, reply checks, and report. No real LLM.

sample_resume ids: exp0-b0 "Built a churn model", exp0-b1 "Cut cost 10%",
exp1-b0 "Wrote SQL reports". sample_job: must_hard1 SQL.
"""
import pytest

from backend.agents.critic import CRITIC_SYSTEM, check_critique, critique, render_critique_input
from backend.llm.client import FakeLLMClient
from backend.schemas.assign_ids import assign_job_ids, assign_resume_ids
from backend.schemas.critique_report import Critique, CritiqueIssue, RewriteVerdict
from backend.schemas.rewrite_result import RewrittenBullet


@pytest.fixture
def resume(sample_resume):
    return assign_resume_ids(sample_resume)


@pytest.fixture
def job(sample_job):
    return assign_job_ids(sample_job)


@pytest.fixture
def rewrites():
    return [
        RewrittenBullet(id="rw0", source_bullet_ids=["exp1-b0"],
                        new_text="Wrote SQL reports for the finance team", targets=["must_hard1"]),
        RewrittenBullet(id="rw1", source_bullet_ids=["exp0-b0", "exp0-b1"],
                        new_text="Built a churn model"),
    ]


def ok(rid):
    return RewriteVerdict(rewrite_id=rid, reason="Same facts.", issues=[])


def bad(rid, words, type_="fabrication"):
    return RewriteVerdict(rewrite_id=rid, reason="r", issues=[
        CritiqueIssue(words=words, type=type_, suggested_fix="f")])


def run(resume, job, rewrites, *replies):
    llm = FakeLLMClient({"critic": [Critique(verdicts=list(v)) for v in replies]})
    return critique(rewrites, resume, job, llm), llm


# ---- input ----
def test_input_shows_entry_sources_new_text_and_targets(resume, job, rewrites):
    text = render_critique_input(rewrites, resume, job)
    exp1 = resume.experience[1]
    assert f"[rw0] entry: {exp1.title}, {exp1.company}" in text
    assert "source [exp1-b0]: " + exp1.bullet_points[0].text in text
    assert "new text: Wrote SQL reports for the finance team" in text
    assert "target [must_hard1]:" in text
    assert "source [exp0-b1]:" in text  # every source of a merge


def test_prompt_names_its_tag():
    assert "<rewrites>" in CRITIC_SYSTEM


# ---- report ----
def test_all_ok_passes_in_one_call(resume, job, rewrites):
    report, llm = run(resume, job, rewrites, [ok("rw0"), ok("rw1")])
    assert report.verdict == "pass" and llm.calls == ["critic"]


def test_issue_flags_only_that_rewrite(resume, job, rewrites):
    report, _ = run(resume, job, rewrites, [bad("rw0", "for the finance team"), ok("rw1")])
    assert report.verdict == "revise"
    assert [v.rewrite_id for v in report.flagged] == ["rw0"] and report.unjudged_ids == []


def test_dropped_fact_quotes_the_sources(resume, job, rewrites):
    report, _ = run(resume, job, rewrites, [ok("rw0"), bad("rw1", "cut cost 10%", "dropped_fact")])
    assert [v.rewrite_id for v in report.flagged] == ["rw1"]


def test_no_rewrites_no_call(resume, job):
    report, llm = run(resume, job, [])
    assert report.verdict == "pass" and llm.calls == []


# ---- reply checks and retry ----
def test_quote_matching_ignores_case_and_punctuation(resume, rewrites):
    reply = Critique(verdicts=[bad("rw0", "For the finance team."), ok("rw1")])
    good, problems = check_critique(reply, rewrites, resume)
    assert problems == [] and set(good) == {"rw0", "rw1"}


@pytest.mark.parametrize("reply, expected", [
    ([ok("rw0")], "rw1: not judged"),
    ([ok("rw0"), ok("rw1"), ok("rw9")], "unknown rewrite id rw9"),
    ([ok("rw0"), ok("rw0"), ok("rw1")], "rw0: judged 2 times"),
    ([bad("rw0", "in production"), ok("rw1")], "'in production' is not in the new text"),
    ([bad("rw0", ""), ok("rw1")], "rw0: fabrication quotes no words"),
    ([ok("rw0"), bad("rw1", "for the finance team", "dropped_fact")],
     "'for the finance team' is not in the sources"),
])
def test_reply_problems(resume, rewrites, reply, expected):
    _, problems = check_critique(Critique(verdicts=reply), rewrites, resume)
    assert any(expected in p for p in problems)


def test_bad_reply_is_retried_once(resume, job, rewrites):
    report, llm = run(resume, job, rewrites, [ok("rw0")], [ok("rw0"), bad("rw1", "churn")])
    assert llm.calls == ["critic", "critic"]
    assert [v.rewrite_id for v in report.flagged] == ["rw1"] and report.unjudged_ids == []


def test_still_unjudged_after_retry_counts_as_flagged(resume, job, rewrites):
    report, llm = run(resume, job, rewrites, [ok("rw0")], [ok("rw0"), bad("rw1", "made up")])
    assert len(llm.calls) == 2
    assert report.unjudged_ids == ["rw1"] and report.verdict == "revise"


def test_good_verdict_from_first_reply_is_kept(resume, job, rewrites):
    report, _ = run(resume, job, rewrites, [ok("rw0")], [ok("rw1")])
    assert report.verdict == "pass"


# ---- revise mode ----
from types import SimpleNamespace  # noqa: E402

from backend.agents.critic import MAX_PASSES  # noqa: E402
from backend.graph.pipeline import PipelineContext, build_review_graph  # noqa: E402
from backend.agents.rewriter import REVISER_SYSTEM, apply_revisions, render_revise_input  # noqa: E402
from backend.schemas.rewrite_result import (  # noqa: E402
    PendingRewrite, RevisedRewrite, RevisionDraft, RewriteResult,
)


def rev(*pairs):
    return RevisionDraft(revisions=[RevisedRewrite(rewrite_id=i, new_text=t) for i, t in pairs])


@pytest.fixture
def result(rewrites):
    return RewriteResult(rewritten_bullets=rewrites)


def test_revise_input_shows_rewrite_and_problems(resume, job, rewrites):
    issue = CritiqueIssue(words="for the finance team", type="fabrication",
                          suggested_fix="Remove who it was for")
    text = render_revise_input([(rewrites[0], [issue])], resume, job)
    assert "your rewrite: Wrote SQL reports for the finance team" in text
    assert 'fabrication: "for the finance team". Fix: Remove who it was for' in text
    assert "<revise_input>" in REVISER_SYSTEM


def test_revision_replaces_text_only(resume, job, result):
    out, revised, withdrawn = apply_revisions(result, rev(("rw0", "Wrote SQL reports")),
                                              {"rw0"}, resume, job)
    rb = out.rewritten_bullets[0]
    assert (rb.id, rb.new_text, rb.source_bullet_ids, rb.targets) == (
        "rw0", "Wrote SQL reports", ["exp1-b0"], ["must_hard1"])
    assert revised == {"rw0"} and withdrawn == set()


def test_revision_goes_through_text_checks(resume, job, result):
    out, _, _ = apply_revisions(result, rev(("rw0", "Wrote 12 SQL reports")), {"rw0"}, resume, job)
    assert [p.rewrite.id for p in out.needs_confirmation] == ["rw0"]
    assert out.needs_confirmation[0].new_numbers == ["12"]


def test_left_out_rewrite_is_withdrawn(resume, job, result):
    out, revised, withdrawn = apply_revisions(result, rev(), {"rw0"}, resume, job)
    assert [rb.id for rb in out.all_rewrites()] == ["rw1"] and withdrawn == {"rw0"}


@pytest.mark.parametrize("draft", [
    rev(("rw1", "Built a churn model fast"),                            # rw1 was not flagged
        ("rw0", "Wrote SQL reports for the finance team")),
    rev(("rw0", "Wrote SQL reports for the finance team")),             # unchanged
    rev(("rw0", "Wrote SQL reports for the finance team"), ("rw0", "Wrote SQL reports")),  # repeat
])
def test_ignored_revisions_leave_rewrite_flagged(resume, job, result, draft):
    out, revised, withdrawn = apply_revisions(result, draft, {"rw0"}, resume, job)
    assert revised == set() and withdrawn == set()
    assert out.all_rewrites()[0].new_text == "Wrote SQL reports for the finance team"


# ---- the loop ----
def loop(resume, job, result, critic_replies, revisions):
    llm = FakeLLMClient({"critic": [Critique(verdicts=list(v)) for v in critic_replies],
                         "rewriter_revise": list(revisions)})
    state = build_review_graph().invoke({"resume": resume, "job": job, "rewrites": result},
                                        context=PipelineContext(llm=llm))
    out = SimpleNamespace(result=state["rewrites"], reports=state["reports"],
                          withdrawn=state["withdrawn"])
    return out, llm


def test_clean_rewrites_pass_in_one_call(resume, job, result):
    out, llm = loop(resume, job, result, [[ok("rw0"), ok("rw1")]], [])
    assert llm.calls == ["critic"] and out.result == result


def test_fixed_rewrite_is_accepted_and_passed_ones_not_reviewed_again(resume, job, result):
    out, llm = loop(resume, job, result,
                    [[bad("rw0", "for the finance team"), ok("rw1")], [ok("rw0")]],
                    [rev(("rw0", "Wrote SQL reports"))])
    assert llm.calls == ["critic", "rewriter_revise", "critic"]
    assert [rb.new_text for rb in out.result.rewritten_bullets] == [
        "Wrote SQL reports", "Built a churn model"]
    assert [v.rewrite_id for v in out.reports[1].flagged] == [] and len(out.reports) == 2


def test_still_flagged_after_last_pass_needs_confirmation(resume, job, result):
    flagged = [bad("rw0", "SQL")]
    out, llm = loop(resume, job, result,
                    [[*flagged, ok("rw1")], flagged, flagged],
                    [rev(("rw0", "Wrote SQL reports now")), rev(("rw0", "Wrote SQL reports"))])
    assert llm.calls.count("critic") == MAX_PASSES
    (p,) = out.result.needs_confirmation
    assert p.rewrite.id == "rw0" and p.critic_issues[0].words == "SQL"
    assert [rb.id for rb in out.result.rewritten_bullets] == ["rw1"]


def test_given_up_rewrite_is_removed(resume, job, result):
    out, llm = loop(resume, job, result, [[bad("rw0", "for the finance team"), ok("rw1")]],
                    [rev()])
    assert llm.calls == ["critic", "rewriter_revise"]
    assert [rb.id for rb in out.result.all_rewrites()] == ["rw1"] and out.withdrawn == ["rw0"]


def test_pending_rewrite_keeps_its_terms_and_gets_critic_issues(resume, job, rewrites):
    result = RewriteResult(rewritten_bullets=[rewrites[1]], needs_confirmation=[
        PendingRewrite(rewrite=rewrites[0], new_terms=["finance"])])
    issues = [bad("rw0", "finance")]
    out, _ = loop(resume, job, result, [[*issues, ok("rw1")], issues, issues],
                  [rev(("rw0", "Wrote SQL reports for the finance team"))] * 2)  # no change
    (p,) = out.result.needs_confirmation
    assert p.new_terms == ["finance"] and p.critic_issues[0].words == "finance"


def test_never_judged_rewrite_is_removed(resume, job, result):
    out, llm = loop(resume, job, result, [[ok("rw1")]] * 6, [])
    assert "rewriter_revise" not in llm.calls
    assert [rb.id for rb in out.result.all_rewrites()] == ["rw1"]
