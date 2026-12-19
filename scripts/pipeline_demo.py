"""Run the pipeline graph on one resume and one job posting, and write what each agent returned.

    .venv/bin/python -m scripts.pipeline_demo
    .venv/bin/python -m scripts.pipeline_demo --from-cache   # re-render, no API calls

The graph streams each node's output as it finishes. If rewrites need your confirmation,
the run pauses and asks you in the terminal, then continues. Afterwards the gap analyzer
runs again on the final resume to show the score change. Raw outputs are cached in
data/eval/pipeline_demo/ (gitignored). The markdown report has the candidate's name and
contact details redacted, so it can be published. The final resume is written as a DOCX
to data/private/ (gitignored: it has the candidate's real name).
"""
import argparse
import json
import logging
import re
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from backend.agents.gap_analyzer import analyze_gaps
from backend.agents.rewriter import _bullet_texts
from backend.assembly.docx_render import render_docx
from backend.graph.pipeline import PipelineContext, assemble_node, build_graph, checkpoint_serde
from backend.llm.client import MODELS, LLMClient
from backend.schemas.assembled_resume import AssembledResume
from backend.schemas.critique_report import CritiqueReport
from backend.schemas.gap_report import GapReport
from backend.schemas.job_posting import JobPosting
from backend.schemas.resume import Resume
from backend.schemas.rewrite_result import RewriteResult

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "eval" / "pipeline_demo"
DEFAULT_OUT = ROOT / "docs" / "notes" / "v0_pipeline_demo.md"
DOCX_DIR = ROOT / "data" / "private"
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
CACHE_VERSION = 3  # 2: graph run with critic loop and confirmation; 3: assembled resume


# ---- running ----
def summary(node: str, u: dict) -> str:
    """One line per streamed update: what the node just returned."""
    if node == "parser":
        return f"{len(_bullet_texts(u['resume']))} bullets and lines"
    if node == "job_analyst":
        j = u["job"]
        return f"{len(j.must_have_skills) + len(j.nice_to_have_skills)} requirements ({j.title})"
    if node == "gap_analyzer":
        g = u["gap"]
        return (f"score {g.match_score}, {len(g.matched_bullet_points)} matched / "
                f"{len(g.weak_bullet_points)} weak bullets, {len(g.missing_requirement_ids)} missing")
    if node == "rewriter":
        r = u["rewrites"]
        return (f"{len(r.rewritten_bullets)} accepted, {len(r.needs_confirmation)} pending, "
                f"{len(u['dropped'])} dropped")
    if node == "critic":
        rep = u["reports"][0]
        return f"pass {u['passes']}: {len(rep.flagged)} flagged, {len(rep.unjudged_ids)} unjudged"
    if node == "revise":
        return f"revised {u['to_review'] or 'none'}, withdrawn {u['withdrawn'] or 'none'}"
    if node == "finalize":
        r = u["rewrites"]
        return f"{len(r.rewritten_bullets)} accepted, {len(r.needs_confirmation)} need your confirmation"
    if node == "confirm":
        d = u.get("decisions", {})
        return (f"approved {[i for i, y in d.items() if y] or 'none'}, "
                f"rejected {[i for i, y in d.items() if not y] or 'none'}") if d else "nothing to confirm"
    if node == "assemble":
        order = [s for s in u["assembled"].sections if s in ("education", "experience")]
        return f"final resume reordered; {order[0]} before {order[1]}"
    return ""


def ask_in_terminal(question: dict) -> dict[str, bool]:
    """The 'frontend': show each pending rewrite, read y/n."""
    print("\n=== The run is paused: these rewrites need your confirmation ===")
    decisions = {}
    for item in question["pending"]:
        print(f"\n[{item['rewrite_id']}]")
        for src in item["sources"]:
            print(f"  before: {src}")
        print(f"  after : {item['new_text']}")
        for why in item["why"]:
            print(f"  why   : {why}")
        reply = ""
        while reply not in ("y", "n"):
            reply = input("  apply this rewrite? [y/n] ").strip().lower()
        decisions[item["rewrite_id"]] = reply == "y"
    print()
    return decisions


def run(resume_pdf: Path, job_txt: Path, llm: LLMClient, ask=ask_in_terminal) -> dict:
    graph = build_graph(checkpointer=InMemorySaver(serde=checkpoint_serde()))
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    ctx = PipelineContext(llm=llm)
    updates: list[tuple[str, dict]] = []
    asked = None

    inp = {"resume_source": str(resume_pdf), "job_description": job_txt.read_text()}
    while inp is not None:  # once, or twice if the run pauses for confirmation
        question = None
        # subgraphs=True also streams the nodes inside the review subgraph
        for _, chunk in graph.stream(inp, config, context=ctx, stream_mode="updates",
                                     subgraphs=True):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    question = update[0].value
                    continue
                if node == "review":  # the subgraph's combined output; its nodes came already
                    continue
                updates.append((node, update or {}))
                print(f"{node} gave: {summary(node, update or {})}", flush=True)
        if question:
            asked = question
            inp = Command(resume={"decisions": ask(question)})
        else:
            inp = None

    state = graph.get_state(config).values
    final, assembled = state["rewrites"], state["assembled"]
    before = llm.tokens_by_agent.get("gap_analyzer", 0)
    if final.rewritten_bullets:
        print("re-scoring the final resume ...", flush=True)
        gap_final = analyze_gaps(assembled.resume, state["job"], llm)
    else:
        gap_final = state["gap"]
    t = dict(llm.tokens_by_agent)
    tokens = {"resume_parser": t.get("resume_parser", 0) + t.get("resume_ocr_cleanup", 0),
              "job_analyst": t.get("job_analyst", 0), "gap_analyzer": before,
              "rewriter": t.get("rewriter", 0), "critic": t.get("critic", 0),
              "rewriter_revise": t.get("rewriter_revise", 0),
              "rescore": t.get("gap_analyzer", 0) - before}

    first = dict(updates[[n for n, _ in updates].index("rewriter")][1])
    loop = []
    for node, u in updates:
        if node == "critic":
            loop.append({"node": "critic", "report": u["reports"][0].model_dump()})
        elif node == "revise":
            loop.append({"node": "revise", "rewrites": u["rewrites"].model_dump(),
                         "to_review": u["to_review"], "withdrawn": u["withdrawn"]})
    finalized = next(u for n, u in updates if n == "finalize")["rewrites"]
    return {"version": CACHE_VERSION, "date": date.today().isoformat(), "models": MODELS,
            "tokens": tokens,
            "resume": state["resume"].model_dump(), "job": state["job"].model_dump(),
            "gap": state["gap"].model_dump(),
            "rewrite": first["rewrites"].model_dump(), "dropped": first["dropped"],
            "loop": loop, "finalized": finalized.model_dump(),
            "question": asked, "decisions": state.get("decisions", {}),
            "final": final.model_dump(), "assembled": assembled.model_dump(),
            "gap_final": gap_final.model_dump()}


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


def render_resume(resume: Resume, sections: list[str] | None = None) -> list[str]:
    order = sections or ["summary", "experience", "education", "projects", "skills",
                         "certifications", "languages", "awards", "publications"]
    lines = []
    for name in order:
        if name == "summary":
            if resume.summary:
                lines += ["**Summary**", "", f"- `summary` {resume.summary.text}", ""]
            continue
        items = getattr(resume, name)
        if not items:
            continue
        heading = name.capitalize()
        if name in ("experience", "education", "projects"):
            lines += [f"**{heading}**", ""]
            for e in items:
                if name == "experience":
                    head = f"{e.title}, {e.company}{dates(e.start_date, e.end_date)}"
                elif name == "education":
                    head = e.degree + (f" in {e.field_of_study}" if e.field_of_study else "")
                    head += f", {e.institution}{dates(e.start_date, e.end_date)}"
                    head += f", GPA {e.gpa}" if e.gpa is not None else ""
                else:
                    head = e.name + (f": {e.description}" if e.description else "")
                lines.append(f"- `{e.id}` *{head}*")
                lines += [f"  - `{b.id}` {b.text}" for b in e.bullet_points]
            lines.append("")
        else:
            lines += [f"**{heading}**", "", " · ".join(f"`{b.id}` {b.text}" for b in items), ""]
    return lines


# ---- the report ----
def render(data: dict) -> str:
    resume = Resume.model_validate(data["resume"])
    job = JobPosting.model_validate(data["job"])
    gap = GapReport.model_validate(data["gap"])
    result = RewriteResult.model_validate(data["rewrite"])
    finalized = RewriteResult.model_validate(data["finalized"])
    gap_final = GapReport.model_validate(data["gap_final"])
    assembled = AssembledResume.model_validate(data["assembled"])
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
          "                                  ├──> 3. gap analyzer ──> 4. rewriter ──> 5. critic ⇄ revise",
          "job posting ─> 2. job analyst ────┘                                              │",
          "                                          7. re-score <── 6. your confirmation <──┘",
          "```", "",
          "Steps 1–6 run as one LangGraph graph; each section is what that node streamed out. "
          "Step 1 and 2 run in parallel. Step 6 pauses the run until the user answers.", ""]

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

    # ---- 5. critic loop ----
    L += ["## 5. Critic loop", "",
          f"Strong model. Checks every rewrite against its sources for fabrication, "
          f"embellishment, keyword stuffing, and dropped facts. Flagged rewrites go back to "
          f"the rewriter, which may fix only the text; the fix is checked again. A rewrite "
          f"that passes is never reviewed again. At most {sum(1 for x in data['loop'] if x['node'] == 'critic')} "
          f"of 3 passes ran. Tokens: critic {tokens['critic']:,}, "
          f"revise {tokens['rewriter_revise']:,}.", ""]
    current = {rb.id: rb.new_text for rb in result.all_rewrites()}
    n = 0
    for step in data["loop"]:
        if step["node"] == "critic":
            n += 1
            rep = CritiqueReport.model_validate(step["report"])
            L += [f"**Pass {n}.** Critic gave this: {len(rep.flagged)} flagged, "
                  f"{len(rep.unjudged_ids)} unjudged.", ""]
            if rep.flagged:
                L += ["| id | type | words | reason | suggested fix |", "|---|---|---|---|---|"]
                L += [f"| `{v.rewrite_id}` | {i.type} | {cell(i.words)} | {cell(v.reason)} | "
                      f"{cell(i.suggested_fix)} |" for v in rep.flagged for i in v.issues]
                L.append("")
        else:
            revised = RewriteResult.model_validate(step["rewrites"])
            new = {rb.id: rb.new_text for rb in revised.all_rewrites()}
            L += ["Rewriter (revise mode) gave this:", ""]
            L += [f"- `{i}`: {cell(current[i])} → **{cell(new[i])}**" for i in step["to_review"]
                  if i in new and new[i] != current.get(i)]
            L += [f"- `{i}`: withdrawn; the original bullet stays" for i in step["withdrawn"]]
            if not step["to_review"] and not step["withdrawn"]:
                L.append("- no change")
            L.append("")
            current |= new
    L += [f"After the loop: {len(finalized.rewritten_bullets)} accepted, "
          f"{len(finalized.needs_confirmation)} need confirmation.", ""]

    # ---- 6. confirmation ----
    L += ["## 6. Your confirmation", "",
          "The graph pauses with `interrupt()` and shows every rewrite that adds something "
          "the sources lack or that the critic still flagged. Only an explicit yes applies it; "
          "a rejected rewrite leaves the original bullet as it was.", ""]
    if data["question"]:
        for item in data["question"]["pending"]:
            yes = data["decisions"].get(item["rewrite_id"]) is True
            L += [f"**`{item['rewrite_id']}`**: {'approved' if yes else 'rejected'}", "", "Before:", ""]
            L += [f"> {src}  " for src in item["sources"]]
            L += ["", "After:", "", f"> {item['new_text']}", ""]
            L += [f"Why it asked: {'; '.join(item['why'])}.", ""]
    else:
        L += ["Nothing needed confirmation, so the run did not pause.", ""]

    # ---- 7. re-score ----
    sf = statuses(gap_final)
    L += ["## 7. Re-score", "",
          f"The gap analyzer runs again on the final resume (accepted and approved rewrites). "
          f"It varies by a few points between runs on the same resume, so small changes are "
          f"noise. Tokens: {tokens['rescore']:,}.", "",
          "| | score |", "|---|---|",
          f"| original resume | {gap.match_score} |",
          f"| final resume | {gap_final.match_score} |", ""]
    changed = [(r, st[r.id], sf[r.id]) for _, r in requirements(job) if st[r.id] != sf[r.id]]
    if changed:
        L += ["Verdicts that changed:", "", "| id | requirement | original | final |",
              "|---|---|---|---|"]
        L += [f"| `{r.id}` | {cell(r.text)} | {a} | {b} |" for r, a, b in changed]
    else:
        L.append("No verdict changed.")
    L += ["", "## Final resume", "",
          "The confirmed rewrites in place, reordered for the job: bullets and skills by the "
          "requirements they support, projects by the distinct requirements they cover, "
          "experience reverse-chronological. "
          + ("Education comes first: the degree is ongoing or recent. "
             if assembled.sections.index("education") < assembled.sections.index("experience")
             else "Experience comes first. ")
          + "The demo also renders it as an ATS-safe DOCX, kept private.", "",
          "<details><summary>Final resume</summary>", ""]
    L += render_resume(assembled.resume, assembled.sections)
    L += ["</details>", ""]
    return "\n".join(L)


def assemble_from_cache(data: dict) -> AssembledResume:
    """Run the assemble node on cached outputs: nodes are plain functions of the state."""
    state = {"resume": Resume.model_validate(data["resume"]),
             "job": JobPosting.model_validate(data["job"]),
             "gap": GapReport.model_validate(data["gap"]),
             "rewrites": RewriteResult.model_validate(data["final"])}
    return assemble_node(state)["assembled"]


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
        if data.get("version") == 2:  # cached before assembly existed: assemble it now
            data["assembled"] = assemble_from_cache(data).model_dump()
            data["version"] = CACHE_VERSION
        if data.get("version") != CACHE_VERSION:
            raise SystemExit("cache is from the old pipeline demo; run without --from-cache")
    else:
        load_dotenv(ROOT / ".env")
        logging.basicConfig(level=logging.ERROR)
        data = run(args.resume, args.job, LLMClient(token_ceiling=500_000))
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data, indent=2))

    hide = sensitive_strings(Resume.model_validate(data["resume"]))
    args.out.write_text(redact(render(data), hide))
    print(f"wrote {args.out.relative_to(ROOT)}")
    docx = DOCX_DIR / f"{args.resume.stem}__{args.job.stem}.docx"
    docx.write_bytes(render_docx(AssembledResume.model_validate(data["assembled"])))
    print(f"wrote {docx.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
