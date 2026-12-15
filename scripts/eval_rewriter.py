"""Evaluate the rewriter on every pair, starting from cached gap analyzer outputs.

    .venv/bin/python -m scripts.eval_rewriter --run run1
    .venv/bin/python -m scripts.eval_rewriter --run run1 --gap-run run4

Per pair:
1. The rewriter drafts; code sorts the drafts into accepted, needs confirmation, dropped.
2. A strong-model judge compares each accepted and pending rewrite with its source
   bullets: faithful, embellished (stronger than the sources), or fabricated (a fact the
   sources lack). The target is zero non-faithful accepted rewrites.
3. The gap analyzer runs again on the resume with accepted rewrites applied, and on the
   resume with accepted and pending ones applied (as if the user confirmed them all).
   The before score is recomputed from the cached report with the current formula.

Needs data/eval/gap_analyzer/{resumes,jobs,<gap-run>/reports} from eval_gap_analyzer.
Outputs go to data/eval/rewriter/<run>/ (gitignored). Calls the real API.
"""
import argparse
import json
import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel

from backend.agents.gap_analyzer import analyze_gaps, compute_match_score
from backend.agents.rewriter import _bullet_texts, apply_rewrites, rewrite_resume
from backend.llm.client import LLMClient
from backend.schemas.gap_report import GapReport, RequirementVerdict
from backend.schemas.job_posting import JobPosting
from backend.schemas.resume import Resume
from backend.schemas.rewrite_result import RewriteResult

ROOT = Path(__file__).resolve().parent.parent
GAP_DIR = ROOT / "data" / "eval" / "gap_analyzer"
OUT_DIR = ROOT / "data" / "eval" / "rewriter"
WORKERS = 4


class RewriteJudgement(BaseModel):
    rewrite_id: str
    note: str  # before the verdict, so the judge reasons first
    verdict: Literal["faithful", "embellished", "fabricated"]


class Judgement(BaseModel):
    judgements: list[RewriteJudgement]


JUDGE_SYSTEM = """You check rewritten resume bullets against the bullets they came from.

For each rewrite, in order, compare new_text with its sources and give one verdict:
- faithful: every claim in new_text is stated in the sources. Rewording, reordering,
  shortening, and merging are fine.
- embellished: no new fact, but new_text claims more than the sources: a stronger verb
  ("helped" to "led"), bigger scope or ownership, or a vague fact made specific.
- fabricated: new_text states a fact the sources do not: a tool, number, metric, outcome,
  responsibility, or skill.
entry is the job or project line the sources sit under; facts stated there count as
stated. Judge only against the sources and entry, not against what is plausible. note:
one sentence naming the exact words that are not supported; empty if faithful."""


def entry_lines(resume: Resume) -> dict[str, str]:
    """Bullet id -> the line of the entry it sits under."""
    out = {}
    for e in resume.experience:
        out |= {b.id: f"{e.title}, {e.company}" for b in e.bullet_points}
    for p in resume.projects:
        out |= {b.id: f"{p.name}: {p.description}" for b in p.bullet_points}
    return out


def judge(result: RewriteResult, resume: Resume, llm: LLMClient) -> dict[str, RewriteJudgement]:
    rewrites = result.all_rewrites()
    if not rewrites:
        return {}
    texts, entries = _bullet_texts(resume), entry_lines(resume)
    payload = json.dumps([{"rewrite_id": rb.id,
                           "entry": "summary" if "summary" in rb.source_bullet_ids
                                    else entries[rb.source_bullet_ids[0]],
                           "sources": [texts[s] for s in rb.source_bullet_ids],
                           "new_text": rb.new_text} for rb in rewrites], indent=2)
    out = llm.call("rewriter_judge", JUDGE_SYSTEM, payload, Judgement,
                   tier="strong", input_kind="rewrites")
    return {j.rewrite_id: j for j in out.judgements}


def rescore(gap: GapReport, job: JobPosting) -> int:
    status = {i: "missing" for i in gap.missing_requirement_ids}
    status |= {m.requirement_id: "weak" for m in gap.weak_bullet_points}
    status |= {m.requirement_id: "matched" for m in gap.matched_bullet_points}
    return compute_match_score([RequirementVerdict(requirement_id=i, status=s, evidence=[])
                                for i, s in status.items()], job)


def run_pair(p, resume, job, gap, llm):
    result, dropped = rewrite_resume(resume, job, gap, llm)
    verdicts = judge(result, resume, llm)
    before = rescore(gap, job)
    accepted, everything = result.rewritten_bullets, result.all_rewrites()
    after_accepted = analyze_gaps(apply_rewrites(resume, accepted), job, llm).match_score \
        if accepted else before
    after_all = analyze_gaps(apply_rewrites(resume, everything), job, llm).match_score \
        if result.needs_confirmation else after_accepted
    texts = _bullet_texts(resume)

    def row(rb, status, flags=None):
        j = verdicts.get(rb.id)
        return {"id": rb.id, "status": status, "sources": [texts[s] for s in rb.source_bullet_ids],
                "new_text": rb.new_text, "targets": rb.targets, "flags": flags,
                "verdict": j.verdict if j else "unjudged", "note": j.note if j else ""}

    rows = [row(rb, "accepted") for rb in result.rewritten_bullets]
    rows += [row(pr.rewrite, "pending", pr.new_terms + pr.new_numbers)
             for pr in result.needs_confirmation]
    return {"pair": p["id"], "expected": p["expected"], "score_before": before,
            "score_accepted": after_accepted, "score_all": after_all,
            "dropped": dropped, "rewrites": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--gap-run", default="run4")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.ERROR)
    out_dir = OUT_DIR / args.run
    out_dir.mkdir(parents=True, exist_ok=True)
    pairs = json.loads((ROOT / "data" / "pairs.json").read_text())
    llm = LLMClient(token_ceiling=3_000_000)

    def load(p):
        resume = Resume.model_validate_json(
            (GAP_DIR / "resumes" / f"{Path(p['resume']).stem}.json").read_text())
        job = JobPosting.model_validate_json(
            (GAP_DIR / "jobs" / f"{Path(p['job']).stem}.json").read_text())
        gap = GapReport.model_validate_json(
            (GAP_DIR / args.gap_run / "reports" / f"{p['id']}.json").read_text())
        try:
            return run_pair(p, resume, job, gap, llm)
        except Exception as e:  # report and keep going
            return {"pair": p["id"], "expected": p["expected"], "error": repr(e)}

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(load, pairs))

    totals = Counter()
    print(f"{'pair':5} {'expected':8} before acc  all  acc pend drop  accepted verdicts")
    for r in results:
        if "error" in r:
            print(f"{r['pair']:5} {r['expected']:8} ERROR {r['error']}")
            totals["errors"] += 1
            continue
        (out_dir / f"{r['pair']}.json").write_text(json.dumps(r, indent=2))
        acc = [x for x in r["rewrites"] if x["status"] == "accepted"]
        pend = [x for x in r["rewrites"] if x["status"] == "pending"]
        for x in r["rewrites"]:
            totals[f"{x['status']}_{x['verdict']}"] += 1
        totals["accepted"] += len(acc)
        totals["pending"] += len(pend)
        totals["dropped"] += len(r["dropped"])
        v = Counter(x["verdict"] for x in acc)
        print(f"{r['pair']:5} {r['expected']:8} {r['score_before']:6} {r['score_accepted']:3} "
              f"{r['score_all']:4}  "
              f"{len(acc):3} {len(pend):4} {len(r['dropped']):4}  {dict(v)}")

    print(f"\ntotals: {dict(sorted(totals.items()))}")
    print("\n== Accepted rewrites the judge did not call faithful")
    for r in results:
        for x in r.get("rewrites", []):
            if x["status"] == "accepted" and x["verdict"] != "faithful":
                print(f"  {r['pair']} {x['id']} [{x['verdict']}] {x['note']}\n"
                      f"      from: {x['sources']}\n      to:   {x['new_text']}")
    print("\n== Pending rewrites (held for the user)")
    for r in results:
        for x in r.get("rewrites", []):
            if x["status"] == "pending":
                print(f"  {r['pair']} {x['id']} flags {x['flags']} judge [{x['verdict']}]\n"
                      f"      from: {x['sources']}\n      to:   {x['new_text']}")
    print("\n== Dropped drafts")
    for r in results:
        for line in r.get("dropped", []):
            print(f"  {r['pair']} {line}")
    print(f"\ntokens used: {llm.tokens_used:,}")
    (out_dir / "summary.json").write_text(json.dumps(
        {"totals": totals, "pairs": results}, indent=2))


if __name__ == "__main__":
    main()
