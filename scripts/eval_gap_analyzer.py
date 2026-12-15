"""Evaluate the gap analyzer, alone and as part of the full pipeline.

    .venv/bin/python -m scripts.eval_gap_analyzer             # all pairs
    .venv/bin/python -m scripts.eval_gap_analyzer --gold-only
    .venv/bin/python -m scripts.eval_gap_analyzer --fresh     # re-parse resumes and jobs
    .venv/bin/python -m scripts.eval_gap_analyzer --run run3  # outputs to a run folder

Pairs come from data/pairs.json; gold labels from data/gold.json, which lists each gold
pair's must-haves and which of them the resume supports.

1. Score sanity, every pair: PDF -> resume parser, posting -> job analyst, then the gap
   analyzer. The match score should rank poor < partial < strong (pairs.json "expected").
2. Isolated, gold pairs: the gold must-haves are the job's requirements, so each verdict
   is one gold label. This measures the gap analyzer alone. Kinds (hard/soft) are taken
   from the extracted requirement each gold item maps to, hard if none.
3. End to end, gold pairs: the strong model maps each gold must-have to the extracted
   requirement ids that cover it. The prediction is the worst status among them
   (missing < weak < matched); a gold item with no extracted requirement is "unmapped",
   a job analyst miss, and counts as unsupported.

Both are scored strict (supported = matched) and lenient (supported = matched or weak).
Disagreements are printed with the model's evidence so a person can check each one.

Parsed resumes and jobs are cached in data/eval/gap_analyzer/ (gitignored) so reruns
measure the gap analyzer, not parser variance. Calls the real API.
"""
import argparse
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

from backend.agents.gap_analyzer import analyze_gaps
from backend.agents.job_analyst import extract_job_posting
from backend.agents.resume_parser import parse_resume
from backend.llm.client import LLMClient
from backend.schemas.assign_ids import assign_job_ids
from backend.schemas.gap_report import GapReport
from backend.schemas.job_posting import JobPosting, SkillBulletPoint
from backend.schemas.resume import Resume

ROOT = Path(__file__).resolve().parent.parent
RESUMES_DIR = ROOT / "data" / "private"
JOBS_DIR = ROOT / "data" / "job_descriptions"
OUT_DIR = ROOT / "data" / "eval" / "gap_analyzer"
WORKERS = 4
RANK = {"unmapped": 0, "missing": 1, "weak": 2, "matched": 3}


# ---- gold must-have -> extracted requirement mapping (end to end) ----
class GoldMapping(BaseModel):
    gold: str
    requirement_ids: list[str]  # extracted requirements that together cover it
    note: str


class Mapping(BaseModel):
    mappings: list[GoldMapping]


MAP_SYSTEM = """You align a hand-written answer key with requirements a program extracted
from the same job posting.

For each gold must-have, in order, list the ids of the extracted requirements that
together cover its meaning. Wording and grouping can differ: a gold item "AWS/GCP, Docker
and Kubernetes" may map to three extracted requirements. List only requirements that are
about the same skill; leave requirement_ids empty if none is. note: one short sentence,
empty if the mapping is plain."""


def map_gold(gold: list[str], job: JobPosting, llm: LLMClient) -> list[list[str]]:
    payload = json.dumps({
        "gold_must_haves": gold,
        "extracted_requirements": [
            {"id": r.id, "text": r.text} for r in job.must_have_skills + job.nice_to_have_skills],
    }, indent=2)
    result = llm.call("gap_eval_mapper", MAP_SYSTEM, payload, Mapping,
                      tier="strong", input_kind="alignment_input")
    if len(result.mappings) != len(gold):
        raise ValueError(f"mapper returned {len(result.mappings)} items for {len(gold)} gold")
    valid = {r.id for r in job.must_have_skills + job.nice_to_have_skills}
    return [[i for i in m.requirement_ids if i in valid] for m in result.mappings]


# ---- helpers ----
def statuses(report: GapReport) -> dict[str, str]:
    """requirement id -> matched / weak / missing, read back from the report."""
    out = {rid: "missing" for rid in report.missing_requirement_ids}
    out.update({m.requirement_id: "weak" for m in report.weak_bullet_points})
    out.update({m.requirement_id: "matched" for m in report.matched_bullet_points})
    return out


def evidence(report: GapReport, rid: str) -> list[str]:
    return [f"[{m.source_id}] {m.evidence}"
            for m in report.matched_bullet_points + report.weak_bullet_points
            if m.requirement_id == rid]


def cached(path: Path, model: type[BaseModel], make, fresh: bool):
    if path.exists() and not fresh:
        return model.model_validate_json(path.read_text())
    obj = make()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj.model_dump_json(indent=2))
    return obj


def confusion(rows: list[dict], lenient: bool) -> dict:
    ok = {"matched", "weak"} if lenient else {"matched"}
    c = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for r in rows:
        pred, gold = r["predicted"] in ok, r["gold_supported"]
        c[("t" if pred == gold else "f") + ("p" if pred else "n")] += 1
    n = sum(c.values())
    c["accuracy"] = round((c["tp"] + c["tn"]) / n, 3) if n else None
    c["precision"] = round(c["tp"] / (c["tp"] + c["fp"]), 3) if c["tp"] + c["fp"] else None
    c["recall"] = round(c["tp"] / (c["tp"] + c["fn"]), 3) if c["tp"] + c["fn"] else None
    return c


def print_metrics(name: str, rows: list[dict]) -> dict:
    out = {}
    print(f"\n== {name}: {len(rows)} gold must-haves")
    for label, lenient in (("strict ", False), ("lenient", True)):
        c = out[label.strip()] = confusion(rows, lenient)
        print(f"  {label} acc {c['accuracy']:.0%}  precision {c['precision']}  "
              f"recall {c['recall']}  (tp {c['tp']} fp {c['fp']} fn {c['fn']} tn {c['tn']})")
    for r in rows:
        pred_ok = r["predicted"] in {"matched", "weak"}
        if r["predicted"] == "weak" or pred_ok != r["gold_supported"]:
            gold = "supported" if r["gold_supported"] else "unsupported"
            print(f"  {r['pair']} {r['gold']!r}: gold {gold}, predicted {r['predicted']}")
            for e in r["evidence"]:
                print(f"      {e}")
    return out


# ---- main ----
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold-only", action="store_true")
    parser.add_argument("--fresh", action="store_true", help="re-parse resumes and jobs")
    parser.add_argument("--run", help="write reports and summary to OUT_DIR/<run>, so "
                        "runs can go in parallel; parsed inputs stay shared")
    args = parser.parse_args()
    run_dir = OUT_DIR / args.run if args.run else OUT_DIR

    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.WARNING)
    gold = json.loads((ROOT / "data" / "gold.json").read_text())
    pairs = json.loads((ROOT / "data" / "pairs.json").read_text())
    if args.gold_only:
        pairs = [p for p in pairs if p["id"] in gold]
    llm = LLMClient(token_ceiling=3_000_000)
    pool = ThreadPoolExecutor(WORKERS)

    # 1. inputs, cached
    resume_files = sorted({p["resume"] for p in pairs})
    job_files = sorted({p["job"] for p in pairs})
    resumes = dict(zip(resume_files, pool.map(lambda f: cached(
        OUT_DIR / "resumes" / f"{Path(f).stem}.json", Resume,
        lambda: parse_resume(RESUMES_DIR / f, llm), args.fresh), resume_files)))
    jobs = dict(zip(job_files, pool.map(lambda f: cached(
        OUT_DIR / "jobs" / f"{Path(f).stem}.json", JobPosting,
        lambda: extract_job_posting((JOBS_DIR / f).read_text(), llm), args.fresh), job_files)))
    print(f"parsed {len(resumes)} resumes, {len(jobs)} jobs")

    # 2. full pipeline on every pair
    def run_pair(p):
        try:
            return analyze_gaps(resumes[p["resume"]], jobs[p["job"]], llm)
        except Exception as e:  # report and keep going
            return e
    reports = dict(zip([p["id"] for p in pairs], pool.map(run_pair, pairs)))

    summary = {"pairs": {}}
    print(f"\n{'pair':5} {'expected':8} {'score':>5}  must-haves: matched/weak/missing")
    for p in sorted(pairs, key=lambda p: ("poor", "partial", "strong").index(p["expected"])):
        rep = reports[p["id"]]
        if isinstance(rep, Exception):
            print(f"{p['id']:5} {p['expected']:8} ERROR {rep!r}")
            summary["pairs"][p["id"]] = {"error": repr(rep)}
            continue
        (run_dir / "reports").mkdir(parents=True, exist_ok=True)
        (run_dir / "reports" / f"{p['id']}.json").write_text(rep.model_dump_json(indent=2))
        st = statuses(rep)
        must = [st[r.id] for r in jobs[p["job"]].must_have_skills]
        counts = "/".join(str(must.count(s)) for s in ("matched", "weak", "missing"))
        print(f"{p['id']:5} {p['expected']:8} {rep.match_score:5}  {counts}")
        summary["pairs"][p["id"]] = {"expected": p["expected"], "score": rep.match_score,
                                     "must_matched_weak_missing": counts}

    # 3 and 4. gold pairs: isolated and end to end
    gold_pairs = [p for p in pairs if p["id"] in gold and not isinstance(reports[p["id"]], Exception)]
    mappings = dict(zip([p["id"] for p in gold_pairs], pool.map(
        lambda p: map_gold(gold[p["id"]]["must_haves"], jobs[p["job"]], llm), gold_pairs)))

    def isolated(p):
        job = jobs[p["job"]]
        kind = {r.id: r.kind for r in job.must_have_skills + job.nice_to_have_skills}
        gold_job = assign_job_ids(JobPosting(
            title=job.title, company=job.company, seniority_level=job.seniority_level,
            must_have_skills=[
                SkillBulletPoint(text=g, kind=kind[ids[0]] if ids else "hard")
                for g, ids in zip(gold[p["id"]]["must_haves"], mappings[p["id"]])]))
        try:
            return gold_job, analyze_gaps(resumes[p["resume"]], gold_job, llm)
        except Exception as e:  # report and keep going
            print(f"{p['id']} isolated ERROR {e!r}")
            return None
    isolated_runs = dict(zip([p["id"] for p in gold_pairs], pool.map(isolated, gold_pairs)))

    iso_rows, e2e_rows = [], []
    for p in gold_pairs:
        g = gold[p["id"]]
        supported = set(g["supported"])
        iso = isolated_runs[p["id"]]
        e2e_rep, e2e_st = reports[p["id"]], statuses(reports[p["id"]])
        for k, (item, ids) in enumerate(zip(g["must_haves"], mappings[p["id"]])):
            base = {"pair": p["id"], "gold": item, "gold_supported": item in supported}
            if iso:
                gold_job, iso_rep = iso
                rid = gold_job.must_have_skills[k].id
                iso_rows.append(base | {"predicted": statuses(iso_rep)[rid],
                                        "evidence": evidence(iso_rep, rid)})
            pred = min((e2e_st[i] for i in ids), key=RANK.get) if ids else "unmapped"
            e2e_rows.append(base | {
                "predicted": pred, "mapped_to": ids,
                "evidence": [f"{i}: {t}" for i in ids for t in evidence(e2e_rep, i)]})

    summary["isolated"] = print_metrics("Isolated (gold must-haves in)", iso_rows)
    summary["end_to_end"] = print_metrics("End to end (extracted must-haves, mapped)", e2e_rows)
    summary["unmapped"] = [f"{r['pair']}: {r['gold']}" for r in e2e_rows if r["predicted"] == "unmapped"]
    summary["rows"] = {"isolated": iso_rows, "end_to_end": e2e_rows}
    print(f"\nunmapped gold must-haves (job analyst misses): {summary['unmapped'] or 'none'}")
    print(f"tokens used: {llm.tokens_used:,}")
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
