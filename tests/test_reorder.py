"""Reordering the final resume: code only, no text changes, nothing removed."""
from datetime import date

import pytest

from backend.assembly.reorder import parse_date, reorder, section_order
from backend.schemas import (
    BulletPoint, CompareBulletPoint, ContactInfo, EducationEntry, ExperienceEntry, GapReport,
    JobPosting,
    ProjectEntry, Resume, SkillBulletPoint,
)
from backend.schemas.assign_ids import assign_job_ids, assign_resume_ids
from backend.schemas.rewrite_result import RewrittenBullet


@pytest.fixture
def job():
    """must_hard0..must_hard2, must_soft3; nice0, nice1, nice2."""
    return assign_job_ids(JobPosting(
        title="Engineer", company="Acme",
        must_have_skills=[SkillBulletPoint(kind="hard", text=t) for t in ("Python", "SQL", "AWS")]
        + [SkillBulletPoint(kind="soft", text="Teamwork")],
        nice_to_have_skills=[SkillBulletPoint(kind="hard", text=t) for t in ("Go", "Rust", "C")]))


def bullets(*texts):
    return [BulletPoint(text=t) for t in texts]


def resume(experience=(), projects=(), skills=()):
    return assign_resume_ids(Resume(
        name="Test User", contact_info=ContactInfo(), experience=list(experience),
        projects=list(projects), skills=bullets(*skills)))


def job_entry(*texts, start=None, end=None, company="A"):
    return ExperienceEntry(company=company, title="Dev", start_date=start, end_date=end,
                           bullet_points=bullets(*texts))


def gap(matched=(), weak=()):
    cmp = lambda pairs: [CompareBulletPoint(source_id=s, requirement_id=r, evidence="e")
                         for s, r in pairs]
    return GapReport(match_score=0, matched_bullet_points=cmp(matched), weak_bullet_points=cmp(weak))


def texts(entry):
    return [b.text for b in entry.bullet_points]


# ---- bullets ----
def test_bullet_covering_most_must_haves_comes_first(job):
    r = resume([job_entry("b0", "b1", "b2")])
    g = gap(matched=[("exp0-b1", "must_hard0"),
                     ("exp0-b2", "must_hard0"), ("exp0-b2", "must_hard1"), ("exp0-b2", "must_soft3")])
    assert texts(reorder(r, job, g).experience[0]) == ["b2", "b1", "b0"]


def test_one_must_have_beats_many_nice_to_haves(job):
    r = resume([job_entry("nice", "must")])
    g = gap(matched=[("exp0-b0", "nice0"), ("exp0-b0", "nice1"), ("exp0-b0", "nice2"),
                     ("exp0-b1", "must_hard0")])
    assert texts(reorder(r, job, g).experience[0]) == ["must", "nice"]


def test_matched_beats_weak(job):
    r = resume([job_entry("weak", "matched")])
    g = gap(matched=[("exp0-b1", "must_hard0")], weak=[("exp0-b0", "must_hard1")])
    assert texts(reorder(r, job, g).experience[0]) == ["matched", "weak"]


def test_ties_keep_the_users_order(job):
    r = resume([job_entry("first", "second", "third")])
    g = gap(matched=[("exp0-b0", "must_hard0"), ("exp0-b2", "must_hard1")])
    assert texts(reorder(r, job, g).experience[0]) == ["first", "third", "second"]


def test_merged_rewrite_gets_the_credit_of_all_its_sources(job):
    # after apply_rewrites, b0+b2 merged into one bullet that kept the id exp0-b0
    r = resume([job_entry("merged b0+b2", "b1")])
    g = gap(matched=[("exp0-b1", "must_hard0"), ("exp0-b2", "must_hard1"), ("exp0-b2", "must_hard2")])
    merge = RewrittenBullet(id="rw0", source_bullet_ids=["exp0-b0", "exp0-b2"], new_text="merged b0+b2")
    assert texts(reorder(r, job, g, [merge]).experience[0]) == ["merged b0+b2", "b1"]


def test_skills_are_reordered_the_same_way(job):
    r = resume(skills=["Go", "Python", "SQL"])
    g = gap(matched=[("skill0", "nice0"), ("skill1", "must_hard0"), ("skill2", "must_hard1")],
            weak=[("skill1", "must_hard2")])
    assert [s.text for s in reorder(r, job, g).skills] == ["Python", "SQL", "Go"]


# ---- projects ----
def test_projects_rank_by_distinct_requirements_including_entry_evidence(job):
    r = resume(projects=[
        ProjectEntry(name="repeats one", bullet_points=bullets("a", "b", "c")),
        ProjectEntry(name="covers two", bullet_points=bullets("x")),
        ProjectEntry(name="entry cited", bullet_points=bullets("y"))])
    g = gap(matched=[("proj0-b0", "must_hard0"), ("proj0-b1", "must_hard0"), ("proj0-b2", "must_hard0"),
                     ("proj1-b0", "must_hard0"), ("proj1-b0", "must_hard1"),
                     ("proj2", "must_hard0"), ("proj2-b0", "must_hard1"), ("proj2-b0", "must_hard2")])
    assert [p.name for p in reorder(r, job, g).projects] == ["entry cited", "covers two", "repeats one"]


# ---- experience order ----
def test_experience_is_reverse_chronological(job):
    r = resume([job_entry(start="2016", end="2020", company="old"),
                job_entry(start="Jul'19", end="Present", company="now"),
                job_entry(start="Jan '15", end="Jan '19", company="older")])
    assert [e.company for e in reorder(r, job, gap()).experience] == ["now", "old", "older"]


def test_experience_keeps_users_order_if_any_date_is_unreadable(job):
    r = resume([job_entry(start="2016", end="2018", company="a"),
                job_entry(company="no dates"),
                job_entry(start="2020", end="Present", company="b")])
    assert [e.company for e in reorder(r, job, gap()).experience] == ["a", "no dates", "b"]


def test_experience_is_never_reordered_by_relevance(job):
    r = resume([job_entry("x", start="2021", end="Present", company="recent"),
                job_entry("y", start="2018", end="2020", company="relevant")])
    g = gap(matched=[("exp1-b0", "must_hard0"), ("exp1-b0", "must_hard1")])
    assert [e.company for e in reorder(r, job, g).experience] == ["recent", "relevant"]


@pytest.mark.parametrize("text, expected", [
    ("Jan '15", (2015, 1)), ("Jul'19", (2019, 7)), ("June 2025", (2025, 6)), ("2016", (2016, 0)),
    ("2014-2008", (2014, 0)), ("Present", (9999, 12)), ("current", (9999, 12)),
    ("'85", (1985, 0)), (None, None), ("", None), ("n/a", None),
])
def test_parse_date(text, expected):
    assert parse_date(text, today=date(2026, 12, 18)) == expected


# ---- the one rule: nothing changes but the order ----
def test_nothing_is_removed_or_changed(job, sample_resume):
    r = assign_resume_ids(sample_resume)
    g = gap(matched=[("exp0-b1", "must_hard0"), ("skill1", "must_hard1"), ("proj0-b0", "nice0")])
    out = reorder(r, job, g)

    def everything(x):
        items = [(b.id, b.text) for e in x.experience + x.education + x.projects for b in e.bullet_points]
        items += [(b.id, b.text) for f in ("skills", "certifications", "languages", "awards", "publications")
                  for b in getattr(x, f)]
        entries = [e.model_dump(exclude={"bullet_points"}) for e in x.experience + x.education + x.projects]
        return sorted(items), sorted(map(str, entries)), x.summary, x.name, x.contact_info

    assert everything(out) == everything(r)
    assert r.experience[0].bullet_points[0].text == "Built a churn model"  # input not mutated


# ---- section order ----
TODAY = date(2026, 12, 18)


def with_degree(end, start=None, experience=True):
    return Resume(name="T", contact_info=ContactInfo(),
                  experience=[job_entry(start="2020", end="2022")] if experience else [],
                  education=[EducationEntry(institution="U", degree="BS", start_date=start, end_date=end)])


@pytest.mark.parametrize("end, edu_first", [
    ("Present", True),        # student
    ("May 2027", True),       # expected graduation
    ("June 2025", True),      # graduated 18 months ago
    ("Dec 2024", True),       # exactly 24 months
    ("Nov 2024", False),      # 25 months: experience first
    ("2019", False),
    (None, False),            # no readable date: experience first
])
def test_education_comes_first_for_students_and_recent_graduates(end, edu_first):
    order = section_order(with_degree(end), today=TODAY)
    assert (order.index("education") < order.index("experience")) == edu_first
    assert order[0] == "summary" and order[3:5] == ["projects", "skills"]


def test_education_comes_first_without_experience():
    order = section_order(with_degree("2015", experience=False), today=TODAY)
    assert order.index("education") < order.index("experience")


def test_year_only_end_date_reads_as_december():
    assert section_order(with_degree("2024"), today=TODAY)[1] == "education"  # Dec 2024: 24 months
