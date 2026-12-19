"""Reorder the final resume for one job. Code only: no text changes, nothing removed.

- Bullets in each entry, and items in skills, certifications, languages, awards and
  publications: most must-haves matched first, then must-haves weak, then nice-to-haves
  matched, then weak. Ties keep the user's order.
- Projects: same ranking over the distinct requirements the project covers.
- Experience and education: reverse-chronological, if every entry has a readable date;
  otherwise the user's order.
- Sections: education before experience for students and recent graduates.
"""
import re
from collections import Counter
from collections.abc import Iterable
from datetime import date

from backend.schemas import GapReport, JobPosting, Resume, RewrittenBullet
from backend.schemas.resume import EducationEntry, ExperienceEntry, ProjectEntry

ONGOING = re.compile(r"present|current|now|ongoing|today", re.IGNORECASE)
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
LISTS = ("skills", "certifications", "languages", "awards", "publications")
RECENT_GRAD_MONTHS = 24  # degree ended this recently, or not yet: education goes first

Credit = dict[str, str]  # requirement id -> "matched" | "weak"


def requirement_credit(gap: GapReport, rewrites: Iterable[RewrittenBullet] = ()) -> dict[str, Credit]:
    """Item id -> the requirements the gap report credits it with. A merged rewrite keeps
    the id of one source, so every source gets the credit of all of them."""
    credit: dict[str, Credit] = {}
    for status, pairs in (("weak", gap.weak_bullet_points), ("matched", gap.matched_bullet_points)):
        for m in pairs:  # matched goes last, so it wins over weak
            credit.setdefault(m.source_id, {})[m.requirement_id] = status
    for rb in rewrites:
        merged = _union(credit.get(s, {}) for s in rb.source_bullet_ids)
        for s in rb.source_bullet_ids:
            credit[s] = dict(merged)
    return credit


def _union(credits: Iterable[Credit]) -> Credit:
    out: Credit = {}
    for c in credits:
        for r, status in c.items():
            if out.get(r) != "matched":
                out[r] = status
    return out


def rank(credit: Credit, must: set[str]) -> tuple[int, int, int, int]:
    """Sort key: smaller sorts first."""
    n = Counter(("must" if r in must else "nice", s) for r, s in credit.items())
    return (-n["must", "matched"], -n["must", "weak"], -n["nice", "matched"], -n["nice", "weak"])


def parse_date(text: str | None, today: date | None = None) -> tuple[int, int] | None:
    """(year, month) from free text like "Jan '15", "May 2022", "Present"; month 0 if
    missing. A range in one field ("2014-2008") gives its latest year. None if unreadable."""
    if not text:
        return None
    if ONGOING.search(text):
        return (9999, 12)
    pivot = (today or date.today()).year % 100
    years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", text)]
    years += [(2000 if int(y) <= pivot else 1900) + int(y) for y in re.findall(r"'\s?(\d{2})\b", text)]
    if not years:
        return None
    month = next((MONTHS[w[:3].lower()] for w in re.findall(r"[A-Za-z]+", text)
                  if w[:3].lower() in MONTHS), 0)
    return (max(years), month)


def chronological(entries: list[ExperienceEntry] | list[EducationEntry]) -> list:
    """Most recent first, by end date (or start date if there is no end). Any entry
    without a readable date: keep the user's order."""
    keys = [(parse_date(e.end_date) or parse_date(e.start_date), parse_date(e.start_date) or (0, 0))
            for e in entries]
    if any(end is None for end, _ in keys):
        return list(entries)
    order = sorted(range(len(entries)), key=lambda i: keys[i], reverse=True)  # stable for ties
    return [entries[i] for i in order]


def project_credit(p: ProjectEntry, credit: dict[str, Credit]) -> Credit:
    """Distinct requirements a project covers: its own evidence plus its bullets'."""
    return _union([credit.get(p.id, {})] + [credit.get(b.id, {}) for b in p.bullet_points])


def reorder(resume: Resume, job: JobPosting, gap: GapReport,
            rewrites: Iterable[RewrittenBullet] = ()) -> Resume:
    """A reordered copy of the final resume (rewrites already applied). `gap` is the report
    on the original resume; `rewrites` are the ones applied, so merges share credit."""
    must = {r.id for r in job.must_have_skills}
    credit = requirement_credit(gap, rewrites)

    def by_credit(items):
        return sorted(items, key=lambda x: rank(credit.get(x.id, {}), must))

    out = resume.model_copy(deep=True)
    for e in out.experience + out.education + out.projects:
        e.bullet_points = by_credit(e.bullet_points)
    for field in LISTS:
        setattr(out, field, by_credit(getattr(out, field)))
    out.experience = chronological(out.experience)
    out.education = chronological(out.education)
    out.projects = sorted(out.projects, key=lambda p: rank(project_credit(p, credit), must))
    return out


def is_recent_graduate(resume: Resume, today: date | None = None) -> bool:
    """A degree that is ongoing, ends in the future, or ended within RECENT_GRAD_MONTHS."""
    today = today or date.today()
    now = today.year * 12 + today.month
    for e in resume.education:
        d = parse_date(e.end_date, today) or parse_date(e.start_date, today)
        if d and (d[0] == 9999 or now - (d[0] * 12 + (d[1] or 12)) <= RECENT_GRAD_MONTHS):
            return True  # a year without a month counts as December: the generous reading
    return False


def section_order(resume: Resume, today: date | None = None) -> list[str]:
    """Summary first, then education and experience (education first for students and
    recent graduates, or if there is no experience), projects, skills, the rest."""
    edu_first = not resume.experience or is_recent_graduate(resume, today)
    middle = ["education", "experience"] if edu_first else ["experience", "education"]
    return ["summary", *middle, "projects", *LISTS]
