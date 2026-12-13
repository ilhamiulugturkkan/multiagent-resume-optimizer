"""Run the job analyst on every posting in data/job_descriptions and score it.

    .venv/bin/python -m scripts.eval_job_analyst            # all postings
    .venv/bin/python -m scripts.eval_job_analyst --gold-only

Checks:
1. Every posting yields a valid JobPosting (schema-valid, unique non-empty ids).
2. Must-have recall against data/gold.json. Gold entries are keyed by pair id; the job
   file comes from data/pairs.json, and pairs sharing a job file are scored once.
   The strong model judges whether each gold must-have appears among the extracted
   must-haves; its verdicts are saved so a person can review them.

Outputs go to data/eval/job_analyst/ (gitignored, like the postings).
Calls the real API: costs a few cents per run.
"""
import argparse
import json
import logging
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel

from backend.agents.job_analyst import extract_job_posting
from backend.llm.client import LLMClient
from backend.schemas.job_posting import JobPosting

ROOT = Path(__file__).resolve().parent.parent
JOBS_DIR = ROOT / "data" / "job_descriptions"
OUT_DIR = ROOT / "data" / "eval" / "job_analyst"


class GoldVerdict(BaseModel):
    gold: str
    verdict: Literal["found", "partial", "in_nice_to_have", "missing"]
    matched: list[str]  # extracted requirement texts that cover it
    note: str


class Judgement(BaseModel):
    verdicts: list[GoldVerdict]


JUDGE_SYSTEM = """You grade a job-posting extractor against a hand-written answer key.

You get the gold must-have requirements, and the extractor's must_have and nice_to_have
lists. For each gold requirement, in order, give one verdict:
- found: the extracted must_have list covers its core meaning, in one item or several
  together. Wording and grouping can differ (a gold item "AWS/GCP, Docker and Kubernetes"
  is found if the extractor lists them as separate items).
- partial: the must_have list covers some but not all of it, or covers it so vaguely a
  resume matcher would miss it.
- in_nice_to_have: it appears only in the nice_to_have list.
- missing: it appears in neither list.
matched: the extracted texts you relied on, copied exactly. note: one short sentence on
what is missing or wrong; empty if found."""


def judge(gold: list[str], job: JobPosting, llm: LLMClient) -> Judgement:
    payload = json.dumps({
        "gold_must_haves": gold,
        "extracted_must_have": [s.text for s in job.must_have_skills],
        "extracted_nice_to_have": [s.text for s in job.nice_to_have_skills],
    }, indent=2)
    return llm.call("job_analyst_judge", JUDGE_SYSTEM, payload, Judgement,
                    tier="strong", input_kind="grading_input")


def check_valid(job: JobPosting) -> list[str]:
    """Problems that would make the JobPosting unusable downstream."""
    problems = []
    JobPosting.model_validate(job.model_dump())
    reqs = job.must_have_skills + job.nice_to_have_skills
    ids = [r.id for r in reqs]
    if not all(ids) or len(ids) != len(set(ids)):
        problems.append("ids empty or duplicated")
    if not job.title.strip():
        problems.append("empty title")
    if not job.must_have_skills:
        problems.append("no must-haves")
    if any(not r.text.strip() for r in reqs):
        problems.append("empty requirement text")
    return problems


def gold_by_job_file() -> dict[str, list[str]]:
    gold = json.loads((ROOT / "data" / "gold.json").read_text())
    pairs = {p["id"]: p["job"] for p in json.loads((ROOT / "data" / "pairs.json").read_text())}
    out: dict[str, list[str]] = {}
    for pair_id, entry in gold.items():
        job_file = pairs[pair_id]
        if job_file in out and out[job_file] != entry["must_haves"]:
            raise ValueError(f"gold must-haves disagree for {job_file}")
        out[job_file] = entry["must_haves"]
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold-only", action="store_true")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.WARNING)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gold = gold_by_job_file()
    llm = LLMClient(token_ceiling=1_000_000)

    files = sorted(JOBS_DIR.glob("*.txt"))
    if args.gold_only:
        files = [f for f in files if f.name in gold]

    summary = {"postings": {}, "recall": {}}
    total_found = total_gold = 0
    for path in files:
        name = path.name
        try:
            job = extract_job_posting(path.read_text(), llm)
            problems = check_valid(job)
        except Exception as e:  # report and keep going
            summary["postings"][name] = {"valid": False, "error": repr(e)}
            print(f"{name:28} INVALID  {e!r}")
            continue
        (OUT_DIR / f"{path.stem}.json").write_text(job.model_dump_json(indent=2))
        summary["postings"][name] = {
            "valid": not problems, "problems": problems,
            "must": len(job.must_have_skills), "nice": len(job.nice_to_have_skills)}
        line = (f"{name:28} {'valid' if not problems else 'PROBLEMS ' + str(problems):8} "
                f"must={len(job.must_have_skills):2} nice={len(job.nice_to_have_skills):2}")

        if name in gold:
            j = judge(gold[name], job, llm)
            found = sum(v.verdict == "found" for v in j.verdicts)
            total_found += found
            total_gold += len(gold[name])
            summary["recall"][name] = {
                "found": found, "gold": len(gold[name]),
                "verdicts": [v.model_dump() for v in j.verdicts]}
            line += f"  recall {found}/{len(gold[name])}"
        print(line)

    if total_gold:
        summary["must_have_recall"] = round(total_found / total_gold, 3)
        print(f"\nMust-have recall: {total_found}/{total_gold} = {total_found / total_gold:.1%}")
        for name, r in summary["recall"].items():
            for v in r["verdicts"]:
                if v["verdict"] != "found":
                    print(f"  {name}: [{v['verdict']}] {v['gold']} -- {v['note']}")
    print(f"tokens used: {llm.tokens_used:,}")
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
