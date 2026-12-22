"""The resume as the user reviews it at the pause."""
import json

import pytest

from backend.assembly.draft import draft_view
from backend.schemas import RewriteResult
from backend.schemas.assign_ids import assign_resume_ids
from backend.schemas.rewrite_result import PendingRewrite, RewrittenBullet


@pytest.fixture
def resume(sample_resume):
    return assign_resume_ids(sample_resume)


def rw(rid, sources, text):
    return RewrittenBullet(id=rid, source_bullet_ids=sources, new_text=text)


def section(view, key):
    return next(s for s in view["sections"] if s["key"] == key)


def test_accepted_rewrites_are_applied_and_keep_what_they_replaced(resume):
    view = draft_view(resume, RewriteResult(rewritten_bullets=[
        rw("rw0", ["exp1-b0"], "Wrote SQL reports for finance")]))
    (b,) = section(view, "experience")["entries"][1]["bullets"]
    assert b == {"id": "exp1-b0", "text": "Wrote SQL reports for finance", "was": ["Wrote SQL reports"]}


def test_a_pending_rewrite_shows_the_original_text_marked(resume):
    view = draft_view(resume, RewriteResult(rewritten_bullets=[], needs_confirmation=[
        PendingRewrite(rewrite=rw("rw0", ["exp1-b0"], "Wrote SQL reports in PyTorch"))]))
    (b,) = section(view, "experience")["entries"][1]["bullets"]
    assert b == {"id": "exp1-b0", "text": "Wrote SQL reports", "pending": "rw0"}


def test_a_pending_merge_is_one_marked_bullet(resume):
    view = draft_view(resume, RewriteResult(rewritten_bullets=[], needs_confirmation=[
        PendingRewrite(rewrite=rw("rw0", ["exp0-b0", "exp0-b1"], "Built a churn model, cut cost"))]))
    bullets = section(view, "experience")["entries"][0]["bullets"]
    assert bullets == [{"id": "exp0-b0", "text": "Built a churn model Cut cost 10%", "pending": "rw0"}]


def test_a_summary_rewrite_replaces_only_the_summary(resume):
    view = draft_view(resume, RewriteResult(rewritten_bullets=[], needs_confirmation=[
        PendingRewrite(rewrite=rw("rw0", ["summary", "exp0-b0"], "Student who built a churn model."))]))
    assert section(view, "summary")["items"] == [
        {"id": "summary", "text": "Data science student.", "pending": "rw0"}]
    assert section(view, "experience")["entries"][0]["bullets"][0] == {
        "id": "exp0-b0", "text": "Built a churn model"}  # a source, not replaced


def test_sections_and_entry_lines_match_the_final_resume(resume):
    view = draft_view(resume, RewriteResult(rewritten_bullets=[]))
    assert view["name"] == "Test User" and view["contact"] == "t@example.com"
    assert [s["title"] for s in view["sections"]] == [
        "Summary", "Experience", "Education", "Projects", "Skills", "Awards"]  # empty ones skipped
    edu = section(view, "education")["entries"][0]
    assert (edu["heading"], edu["detail"]) == ("BS", "UMD")
    assert [i["text"] for i in section(view, "skills")["items"]] == ["Python", "SQL"]
    json.dumps(view)  # plain data: it goes straight to the client
