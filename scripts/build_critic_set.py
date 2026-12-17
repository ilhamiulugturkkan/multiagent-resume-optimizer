"""Build the critic's regression set from past rewriter runs, for hand labeling.

    .venv/bin/python -m scripts.build_critic_set

Takes every rewrite the faithfulness judge did not call faithful, plus a seeded sample of
faithful ones, from data/eval/rewriter/run*/ and the pipeline demo. Writes
data/eval/critic/regression.json (gitignored: it holds resume text).

Each case starts with a suggested label taken from the judge. Labeling: read the case,
fix "label" (an empty list means the rewrite is fine, otherwise one entry per problem,
with the issue type and the words at fault), then set "confirmed" to true. Types:
fabrication, embellishment, keyword_stuffing, dropped_fact. The judge never checked for
dropped facts or keyword stuffing, so look for those in every case, faithful ones too.
"""
import json
import random
from pathlib import Path

from backend.agents.rewriter import _bullet_texts
from backend.schemas.job_posting import JobPosting
from backend.schemas.resume import Resume

ROOT = Path(__file__).resolve().parent.parent
REWRITER_DIR = ROOT / "data" / "eval" / "rewriter"
GAP_DIR = ROOT / "data" / "eval" / "gap_analyzer"
DEMO_DIR = ROOT / "data" / "eval" / "pipeline_demo"
OUT = ROOT / "data" / "eval" / "critic" / "regression.json"
FAITHFUL_SAMPLE = 20
SEED = 0
JUDGE_TO_TYPE = {"embellished": "embellishment", "fabricated": "fabrication"}

# Demo rewrites have no judge verdict; these were found by reading the demo report.
DEMO_LABELS = {
    "rw0": [{"type": "dropped_fact", "words": "no network, read-only filesystem, "
                                              "non-root user, CPU/memory/process limits"}],
    "rw2": [{"type": "embellishment", "words": "Diagnosed"}],
}


def entry_lines(resume: Resume) -> dict[str, str]:
    """Bullet id -> the line of the entry it sits under."""
    out = {"summary": "summary"}
    for e in resume.experience:
        out |= {b.id: f"{e.title}, {e.company}" for b in e.bullet_points}
    for p in resume.projects:
        out |= {b.id: p.name + (f": {p.description}" if p.description else "")
                for b in p.bullet_points}
    return out


def make_case(case_id, origin, resume, job, source_ids, new_text, targets, status,
              judge_verdict, judge_note, label):
    texts, entries = _bullet_texts(resume), entry_lines(resume)
    req_text = {r.id: r.text for r in job.must_have_skills + job.nice_to_have_skills}
    return {"case_id": case_id, "origin": origin, "status": status,
            "entry": entries[source_ids[0]],
            "sources": [{"id": s, "text": texts[s]} for s in source_ids],
            "new_text": new_text,
            "targets": [{"id": t, "text": req_text.get(t, "?")} for t in targets],
            "judge_verdict": judge_verdict, "judge_note": judge_note,
            "label": label, "confirmed": False}


def from_runs() -> tuple[list[dict], list[dict]]:
    """Non-faithful and faithful cases from the rewriter eval runs."""
    pairs = {p["id"]: p for p in json.loads((ROOT / "data" / "pairs.json").read_text())}
    bad, good, seen, unmatched = [], [], set(), 0
    for f in sorted(REWRITER_DIR.glob("run*/p*.json")):
        run, row = f.parent.name, json.loads(f.read_text())
        p = pairs[row["pair"]]
        resume = Resume.model_validate_json(
            (GAP_DIR / "resumes" / f"{Path(p['resume']).stem}.json").read_text())
        job = JobPosting.model_validate_json(
            (GAP_DIR / "jobs" / f"{Path(p['job']).stem}.json").read_text())
        by_text = {t: i for i, t in _bullet_texts(resume).items()}
        for r in row["rewrites"]:
            key = (tuple(r["sources"]), r["new_text"])
            if key in seen:
                continue  # the same rewrite came back in another run
            seen.add(key)
            ids = [by_text.get(s) for s in r["sources"]]
            if None in ids:
                unmatched += 1
                continue
            verdict = r["verdict"]
            label = ([] if verdict == "faithful" else
                     [{"type": JUDGE_TO_TYPE[verdict], "words": ""}])
            case = make_case("", f"{run}/{row['pair']}/{r['id']}", resume, job, ids,
                             r["new_text"], r["targets"], r["status"], verdict, r["note"],
                             label)
            (good if verdict == "faithful" else bad).append(case)
    if unmatched:
        print(f"skipped {unmatched} rewrites whose sources no longer match the cached resume")
    return bad, good


def from_demo() -> list[dict]:
    cases = []
    for f in sorted(DEMO_DIR.glob("*.json")):
        d = json.loads(f.read_text())
        resume, job = Resume.model_validate(d["resume"]), JobPosting.model_validate(d["job"])
        rewrites = d["rewrite"]["rewritten_bullets"] + [
            p["rewrite"] for p in d["rewrite"]["needs_confirmation"]]
        for rb in rewrites:
            label = DEMO_LABELS.get(rb["id"], [])
            cases.append(make_case("", f"demo/{f.stem}/{rb['id']}", resume, job,
                                   rb["source_bullet_ids"], rb["new_text"], rb["targets"],
                                   "accepted", "unjudged", "", label))
    return cases


def main() -> None:
    if OUT.exists() and any(c["confirmed"] for c in json.loads(OUT.read_text())):
        raise SystemExit(f"{OUT.relative_to(ROOT)} has confirmed labels; move it aside first")
    bad, good = from_runs()
    random.Random(SEED).shuffle(good)
    cases = bad + from_demo() + good[:FAITHFUL_SAMPLE]
    for i, c in enumerate(cases):
        c["case_id"] = f"c{i:02d}"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(cases, indent=2, ensure_ascii=False))
    flagged = sum(bool(c["label"]) for c in cases)
    print(f"wrote {len(cases)} cases to {OUT.relative_to(ROOT)}: "
          f"{flagged} with a suggested issue, {len(cases) - flagged} suggested fine")


if __name__ == "__main__":
    main()
