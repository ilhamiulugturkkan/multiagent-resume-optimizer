"""Run every agent on one resume and one job posting, and write what each one returned.

    .venv/bin/python -m scripts.pipeline_demo
    .venv/bin/python -m scripts.pipeline_demo --from-cache   # re-render, no API calls

Stages: resume parser -> job analyst -> gap analyzer -> rewriter, then the gap analyzer
again on the rewritten resume to show the score change. Raw outputs are cached in
data/eval/pipeline_demo/ (gitignored). The markdown report has the candidate's name and
contact details redacted, so it can be published.
"""
import argparse
import json
import logging
import re
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from backend.agents.gap_analyzer import analyze_gaps
from backend.agents.job_analyst import extract_job_posting
from backend.agents.resume_parser import parse_resume
from backend.agents.rewriter import _bullet_texts, apply_rewrites, rewrite_resume
from backend.llm.client import MODELS, LLMClient
from backend.schemas.gap_report import GapReport
from backend.schemas.job_posting import JobPosting
from backend.schemas.resume import Resume
from backend.schemas.rewrite_result import RewriteResult

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "eval" / "pipeline_demo"
DEFAULT_OUT = ROOT / "docs" / "notes" / "v0_pipeline_demo.md"
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


# ---- running ----
def run(resume_pdf: Path, job_txt: Path, llm: LLMClient) -> dict:
    tokens = {}

    def stage(name, fn):
        before = llm.tokens_used
        print(f"running {name} ...", flush=True)
        out = fn()
        tokens[name] = llm.tokens_used - before
        return out

    resume = stage("resume_parser", lambda: parse_resume(resume_pdf, llm))
    job = stage("job_analyst", lambda: extract_job_posting(job_txt.read_text(), llm))
    gap = stage("gap_analyzer", lambda: analyze_gaps(resume, job, llm))
    result, dropped = stage("rewriter", lambda: rewrite_resume(resume, job, gap, llm))
    accepted = result.rewritten_bullets
    gap_accepted = stage("gap_after_accepted", lambda: analyze_gaps(
        apply_rewrites(resume, accepted), job, llm)) if accepted else gap
    gap_all = stage("gap_after_all", lambda: analyze_gaps(
        apply_rewrites(resume, result.all_rewrites()), job, llm)) \
        if result.needs_confirmation else gap_accepted
    return {"date": date.today().isoformat(), "models": MODELS, "tokens": tokens,
            "resume": resume.model_dump(), "job": job.model_dump(), "gap": gap.model_dump(),
            "rewrite": result.model_dump(), "dropped": dropped,
            "gap_accepted": gap_accepted.model_dump(), "gap_all": gap_all.model_dump()}


# ---- redaction ----
def sensitive_strings(resume: Resume) -> dict[str, str]:
    """String to hide -> its placeholder. Longest first, so a full URL goes before its handle."""
    out = {}
    c = resume.contact_info
    for value, label in ((c.email, "[email]"), (c.phone, "[phone]"),
                         (c.linkedin_url, "[linkedin]"), (c.github_url, "[github]"),
                         (c.portfolio_url, "[website]")):
        if value:
            out[value] = label
            handle = value.rstrip("/").rsplit("/", 1)[-1].split("@")[0]
            if len(handle) >= 4:
                out[handle] = label
    out[resume.name] = "[Candidate]"
    out |= {part: "[Candidate]" for part in resume.name.split() if len(part) >= 3}
    return dict(sorted(out.items(), key=lambda kv: -len(kv[0])))


def redact(text: str, hide: dict[str, str]) -> str:
    for s, label in hide.items():
        text = re.sub(re.escape(s), label, text, flags=re.IGNORECASE)
    text = EMAIL_RE.sub("[email]", text)
    leaks = [s for s in hide if s.lower() in text.lower()]
    if leaks:
        raise RuntimeError(f"redaction left {len(leaks)} sensitive strings in the report")
    return text


# ---- rendering helpers ----
def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def statuses(gap: GapReport) -> dict[str, str]:
    out = {i: "missing" for i in gap.missing_requirement_ids}
    out |= {m.requirement_id: "weak" for m in gap.weak_bullet_points}
    out |= {m.requirement_id: "matched" for m in gap.matched_bullet_points}
    return out


def requirements(job: JobPosting):
    return ([("must-have", r) for r in job.must_have_skills]
            + [("nice-to-have", r) for r in job.nice_to_have_skills])


def dates(start, end) -> str:
    span = " – ".join(d for d in (start, end) if d)
    return f" ({span})" if span else ""


def render_resume(resume: Resume) -> list[str]:
    lines = []
    if resume.summary:
        lines += ["**Summary**", "", f"- `summary` {resume.summary.text}", ""]
    for heading, entries in (("Experience", resume.experience), ("Education", resume.education),
                             ("Projects", resume.projects)):
        if not entries:
            continue
        lines += [f"**{heading}**", ""]
        for e in entries:
            if heading == "Experience":
                head = f"{e.title}, {e.company}{dates(e.start_date, e.end_date)}"
            elif heading == "Education":
                head = e.degree + (f" in {e.field_of_study}" if e.field_of_study else "")
                head += f", {e.institution}{dates(e.start_date, e.end_date)}"
                head += f", GPA {e.gpa}" if e.gpa is not None else ""
            else:
                head = e.name + (f": {e.description}" if e.description else "")
            lines.append(f"- `{e.id}` *{head}*")
            lines += [f"  - `{b.id}` {b.text}" for b in e.bullet_points]
        lines.append("")
    for heading, items in (("Skills", resume.skills), ("Certifications", resume.certifications),
                           ("Languages", resume.languages), ("Awards", resume.awards),
                           ("Publications", resume.publications)):
        if items:
            lines += [f"**{heading}**", "", " · ".join(f"`{b.id}` {b.text}" for b in items), ""]
    return lines


# ---- the report ----
def render(data: dict) -> str:
    resume = Resume.model_validate(data["resume"])
    job = JobPosting.model_validate(data["job"])
    gap = GapReport.model_validate(data["gap"])
    result = RewriteResult.model_validate(data["rewrite"])
    gap_accepted = GapReport.model_validate(data["gap_accepted"])
    gap_all = GapReport.model_validate(data["gap_all"])
    texts = _bullet_texts(resume)
    req_text = {r.id: r.text for _, r in requirements(job)}
    tokens = data["tokens"]
    L = []

    L += ["# Pipeline demo: one resume, one job posting", "",
          f"Run on {data['date']}. Fast model: `{data['models']['fast']}`, "
          f"strong model: `{data['models']['strong']}`. "
          f"Tokens: {sum(tokens.values()):,} in total.", "",
          "Every agent's output is shown below, in pipeline order. The candidate's name and "
          "contact details are redacted. Ids in `code` are assigned by code, and later "
          "agents cite them.", "",
          "```",
          "resume PDF ──> 1. resume parser ──┐",
          "                                  ├──> 3. gap analyzer ──> 4. rewriter ──> 5. re-score",
          "job posting ─> 2. job analyst ────┘",
          "```", ""]

    L += ["## 1. Resume parser", "",
          f"Fast model. Reads the PDF and splits it into sections and bullets. "
          f"Tokens: {tokens['resume_parser']:,}.", "",
          "Resume parser gave this:", ""]
    L += render_resume(resume)

    L += ["## 2. Job analyst", "",
          f"Fast model. Turns the posting into requirements. Code assigns the ids. "
          f"Tokens: {tokens['job_analyst']:,}.", "",
          f"Job analyst gave this: **{job.title}** at **{job.company}**"
          + (f", {job.location}" if job.location else "")
          + (f", seniority: {job.seniority_level}" if job.seniority_level else "") + ".", "",
          "| id | group | kind | requirement |", "|---|---|---|---|"]
    L += [f"| `{r.id}` | {g} | {r.kind} | {cell(r.text)} |" for g, r in requirements(job)]
    L += ["", f"Keywords: {', '.join(job.keywords) or 'none'}.", ""]

    st = statuses(gap)
    counts = {s: sum(v == s for v in st.values()) for s in ("matched", "weak", "missing")}
    L += ["## 3. Gap analyzer", "",
          f"Strong model. Judges every requirement as matched, weak, or missing and cites "
          f"the resume ids it relies on. Code checks the ids and computes the score from hard "
          f"requirements only. Tokens: {tokens['gap_analyzer']:,}.", "",
          f"Gap analyzer gave this: match score **{gap.match_score}/100**. "
          f"{counts['matched']} matched, {counts['weak']} weak, {counts['missing']} missing.", "",
          "| id | requirement | verdict | evidence |", "|---|---|---|---|"]
    for _, r in requirements(job):
        ev = [m for m in gap.matched_bullet_points + gap.weak_bullet_points
              if m.requirement_id == r.id]
        ev_cell = "<br>".join(f"`{m.source_id}` {cell(m.evidence)}" for m in ev) or "–"
        L.append(f"| `{r.id}` | {cell(r.text)} | **{st[r.id]}** | {ev_cell} |")
    L.append("")

    def rewrite_block(rb, extra=None):
        out = [f"**`{rb.id}`** targets "
               + ", ".join(f"`{t}` ({req_text[t]})" for t in rb.targets), "",
               "Before:", ""]
        out += [f"> `{s}` {texts[s]}  " for s in rb.source_bullet_ids]
        out += ["", "After:", "", f"> {rb.new_text}", ""]
        if extra:
            out += [extra, ""]
        return out

    L += ["## 4. Rewriter", "",
          f"Strong model. Rewords bullets toward the requirements the resume supports; it "
          f"never sees the missing ones. Code then sorts every draft: accepted, held for the "
          f"user's confirmation (it adds a term or number its sources lack), or dropped "
          f"(it breaks a structural rule). Tokens: {tokens['rewriter']:,}.", "",
          f"Rewriter gave this: {len(result.rewritten_bullets)} accepted, "
          f"{len(result.needs_confirmation)} need confirmation, {len(data['dropped'])} dropped.",
          "", "### Accepted", ""]
    for rb in result.rewritten_bullets:
        L += rewrite_block(rb)
    if not result.rewritten_bullets:
        L += ["None.", ""]
    L += ["### Needs confirmation", ""]
    for p in result.needs_confirmation:
        adds = ", ".join(f"`{x}`" for x in p.new_terms + p.new_numbers)
        L += rewrite_block(p.rewrite, f"Held because it adds: {adds}.")
    if not result.needs_confirmation:
        L += ["None.", ""]
    L += ["### Dropped", "", "Drafts the sorter rejected, with its reason:", ""]
    L += [f"- {cell(d)}" for d in data["dropped"]] or ["None."]
    L.append("")

    sa, sall = statuses(gap_accepted), statuses(gap_all)
    L += ["## 5. Re-score", "",
          "The gap analyzer runs again on the rewritten resume: once with the accepted "
          "rewrites, once with every rewrite as if the user confirmed them all. The gap "
          "analyzer varies by a few points between runs on the same resume, so small "
          "changes are noise.", "",
          "| | score |", "|---|---|",
          f"| original resume | {gap.match_score} |",
          f"| with accepted rewrites | {gap_accepted.match_score} |",
          f"| with accepted + confirmed rewrites | {gap_all.match_score} |", ""]
    changed = [(r, st[r.id], sa[r.id], sall[r.id]) for _, r in requirements(job)
               if not st[r.id] == sa[r.id] == sall[r.id]]
    if changed:
        L += ["Verdicts that changed:", "",
              "| id | requirement | original | accepted | accepted + confirmed |",
              "|---|---|---|---|---|"]
        L += [f"| `{r.id}` | {cell(r.text)} | {a} | {b} | {c} |" for r, a, b, c in changed]
    else:
        L.append("No verdict changed.")
    L += ["", "<details><summary>Final resume with the accepted rewrites</summary>", ""]
    L += render_resume(apply_rewrites(resume, result.rewritten_bullets))
    L += ["</details>", ""]
    return "\n".join(L)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", type=Path, default=ROOT / "data" / "private" / "ilhami.pdf")
    parser.add_argument("--job", type=Path,
                        default=ROOT / "data" / "job_descriptions" / "software_eng.txt")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--from-cache", action="store_true", help="re-render the last run")
    args = parser.parse_args()

    cache = CACHE_DIR / f"{args.resume.stem}__{args.job.stem}.json"
    if args.from_cache:
        data = json.loads(cache.read_text())
    else:
        load_dotenv(ROOT / ".env")
        logging.basicConfig(level=logging.ERROR)
        data = run(args.resume, args.job, LLMClient(token_ceiling=500_000))
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data, indent=2))

    hide = sensitive_strings(Resume.model_validate(data["resume"]))
    args.out.write_text(redact(render(data), hide))
    print(f"wrote {args.out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
