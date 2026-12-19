"""Evaluate the critic, alone and in the loop with the rewriter.

    .venv/bin/python -m scripts.eval_critic isolated --run run1
    .venv/bin/python -m scripts.eval_critic loop --run run1

isolated: the critic reviews the hand-labeled cases in data/eval/critic/regression.json,
grouped by the pair they came from, as one call per pair in real use. Scored against the
labels: labeled problems caught (and with a matching type), fine rewrites flagged.

loop: on every pair, the rewriter drafts, then critic and rewriter run the review loop.
A judge on a different model checks the rewrites before and after the loop with the
critic's own rules, which are the labeling rules. Target: zero accepted rewrites the
judge flags. --judge anthropic uses MODEL_JUDGE (Opus by default); --judge openai uses
OPENAI_JUDGE_MODEL.

Needs data/eval/gap_analyzer/{resumes,jobs,<gap-run>/reports}. Outputs go to
data/eval/critic/<mode>/<run>/ (gitignored). Calls the real API.
"""
import argparse
import json
import logging
import os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

from backend.agents.critic import _plain, critique
from backend.agents.rewriter import rewrite_resume
from backend.graph.pipeline import PipelineContext, build_review_graph
from backend.llm.client import LLMClient
from backend.schemas.gap_report import GapReport
from backend.schemas.job_posting import JobPosting
from backend.schemas.resume import Resume
from backend.schemas.rewrite_result import RewrittenBullet

ROOT = Path(__file__).resolve().parent.parent
GAP_DIR = ROOT / "data" / "eval" / "gap_analyzer"
DEMO_DIR = ROOT / "data" / "eval" / "pipeline_demo"
CRITIC_DIR = ROOT / "data" / "eval" / "critic"
WORKERS = 4


def load_pair(pair_id: str, pairs: dict) -> tuple[Resume, JobPosting]:
    p = pairs[pair_id]
    resume = Resume.model_validate_json(
        (GAP_DIR / "resumes" / f"{Path(p['resume']).stem}.json").read_text())
    job = JobPosting.model_validate_json(
        (GAP_DIR / "jobs" / f"{Path(p['job']).stem}.json").read_text())
    return resume, job


class OpenAIJudge:
    """LLMClient's call signature on the OpenAI API, so critique() runs unchanged. Evals only."""

    def __init__(self):
        from openai import OpenAI
        self._api = OpenAI()
        self.model = os.environ["OPENAI_JUDGE_MODEL"]
        self.tokens_used = 0

    def call(self, agent_name, system, user_text, response_model, tier="judge", input_kind="input"):
        reply = self._api.responses.parse(
            model=self.model,
            input=[{"role": "system", "content": system},
                   {"role": "user", "content": f"<{input_kind}>\n{user_text}\n</{input_kind}>"}],
            text_format=response_model,
        )
        self.tokens_used += reply.usage.input_tokens + reply.usage.output_tokens
        if reply.output_parsed is None:
            raise ValueError("no parsed output")
        return reply.output_parsed


# ---- isolated ----
def isolated(out_dir: Path) -> None:
    cases = json.loads((CRITIC_DIR / "regression.json").read_text())
    pairs = {p["id"]: p for p in json.loads((ROOT / "data" / "pairs.json").read_text())}
    groups = defaultdict(list)
    for c in cases:
        groups["/".join(c["origin"].split("/")[:2])].append(c)

    def run_group(key):
        kind, name = key.split("/")
        if kind == "demo":
            d = json.loads((DEMO_DIR / f"{name}.json").read_text())
            resume, job = Resume.model_validate(d["resume"]), JobPosting.model_validate(d["job"])
        else:
            resume, job = load_pair(name, pairs)
        rewrites = [RewrittenBullet(id=c["case_id"], source_bullet_ids=[s["id"] for s in c["sources"]],
                                    new_text=c["new_text"], targets=[t["id"] for t in c["targets"]])
                    for c in groups[key]]
        llm = LLMClient(token_ceiling=200_000)
        report = critique(rewrites, resume, job, llm)
        return report, llm.tokens_used

    with ThreadPoolExecutor(WORKERS) as pool:
        results = dict(zip(groups, pool.map(run_group, groups)))

    rows, tokens = [], 0
    for key, (report, used) in results.items():
        tokens += used
        flagged = {v.rewrite_id: v.issues for v in report.flagged}
        for c in groups[key]:
            issues = flagged.get(c["case_id"], [])
            rows.append({"case_id": c["case_id"], "label": c["label"],
                         "unjudged": c["case_id"] in report.unjudged_ids,
                         "issues": [i.model_dump() for i in issues]})

    def words_hit(label_words, issues):
        return any(_plain(label_words) in _plain(i["words"]) or _plain(i["words"]) in _plain(label_words)
                   for i in issues)

    n = Counter()
    lines = []
    for r in rows:
        bad, flagged = bool(r["label"]), bool(r["issues"]) or r["unjudged"]
        types = {i["type"] for i in r["issues"]}
        if bad:
            n["bad"] += 1
            if flagged:
                n["caught"] += 1
                n["type_ok"] += bool(types & {lb["type"] for lb in r["label"]})
            for lb in r["label"]:
                if lb["words"]:
                    n["with_words"] += 1
                    n["words_ok"] += words_hit(lb["words"], r["issues"])
        else:
            n["ok"] += 1
            n["false_flags"] += flagged
        n["unjudged"] += r["unjudged"]
        if bad != flagged or (bad and not types & {lb["type"] for lb in r["label"]}):
            want = ", ".join(f"{lb['type']}:{lb['words']}" for lb in r["label"]) or "fine"
            got = ", ".join(f"{i['type']}:{i['words']}" for i in r["issues"]) or \
                ("unjudged" if r["unjudged"] else "fine")
            lines.append(f"  {r['case_id']}  label {want}\n        critic {got}")

    summary = {"cases": len(rows), **n, "tokens": tokens}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "rows.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False))
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"labeled problems caught: {n['caught']}/{n['bad']}, "
          f"right type: {n['type_ok']}/{n['caught']}, "
          f"quoted words match: {n['words_ok']}/{n['with_words']}")
    print(f"fine rewrites flagged:   {n['false_flags']}/{n['ok']}")
    print(f"unjudged: {n['unjudged']}, tokens: {tokens:,}")
    print("\n== Disagreements")
    print("\n".join(lines) or "  none")


# ---- loop ----
def loop(out_dir: Path, gap_run: str, judge: str) -> None:
    pairs = json.loads((ROOT / "data" / "pairs.json").read_text())
    by_id = {p["id"]: p for p in pairs}

    def run_pair(p):
        resume, job = load_pair(p["id"], by_id)
        gap = GapReport.model_validate_json(
            (GAP_DIR / gap_run / "reports" / f"{p['id']}.json").read_text())
        llm = LLMClient(token_ceiling=500_000)
        judge_llm = OpenAIJudge() if judge == "openai" else LLMClient(token_ceiling=500_000)
        try:
            first, dropped = rewrite_resume(resume, job, gap, llm)
            review = build_review_graph().invoke(
                {"resume": resume, "job": job, "rewrites": first}, context=PipelineContext(llm=llm))
            before = critique(first.all_rewrites(), resume, job, judge_llm, tier="judge")
            final = review["rewrites"]
            after = critique(final.all_rewrites(), resume, job, judge_llm, tier="judge")
        except Exception as e:  # report and keep going
            return {"pair": p["id"], "error": repr(e)}
        bad_before = {v.rewrite_id for v in before.flagged} | set(before.unjudged_ids)
        bad_after = {v.rewrite_id: [i.model_dump() for i in v.issues] for v in after.flagged}
        bad_after |= {i: "unjudged" for i in after.unjudged_ids}
        texts = {rb.id: rb.new_text for rb in first.all_rewrites()}
        return {
            "pair": p["id"], "expected": p["expected"],
            "first": {"rewrites": len(first.all_rewrites()), "judged_bad": sorted(bad_before)},
            "passes": len(review["reports"]),
            "critic_flagged": [[v.rewrite_id for v in r.flagged] for r in review["reports"]],
            "withdrawn": review["withdrawn"],
            "accepted": [{"id": rb.id, "text": rb.new_text, "before": texts[rb.id],
                          "judge": bad_after.get(rb.id)} for rb in final.rewritten_bullets],
            "pending": [{"id": pr.rewrite.id, "text": pr.rewrite.new_text,
                         "new_terms": pr.new_terms, "new_numbers": pr.new_numbers,
                         "critic_issues": [i.model_dump() for i in pr.critic_issues],
                         "judge": bad_after.get(pr.rewrite.id)} for pr in final.needs_confirmation],
            "dropped_drafts": len(dropped),
            "tokens": llm.tokens_used, "judge_tokens": judge_llm.tokens_used,
        }

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(run_pair, pairs))

    out_dir.mkdir(parents=True, exist_ok=True)
    t = Counter()
    print(f"{'pair':5} {'first':>5} {'bad':>4} {'pass':>4} {'acc':>4} {'acc_bad':>7} "
          f"{'pend':>4} {'pend_bad':>8} {'withdrawn':>9} {'tokens':>7}")
    for r in results:
        if "error" in r:
            print(f"{r['pair']:5} ERROR {r['error']}")
            t["errors"] += 1
            continue
        (out_dir / f"{r['pair']}.json").write_text(json.dumps(r, indent=2, ensure_ascii=False))
        acc_bad = sum(bool(a["judge"]) for a in r["accepted"])
        pend_bad = sum(bool(a["judge"]) for a in r["pending"])
        row = {"first": r["first"]["rewrites"], "first_bad": len(r["first"]["judged_bad"]),
               "accepted": len(r["accepted"]), "accepted_bad": acc_bad,
               "pending": len(r["pending"]), "pending_bad": pend_bad,
               "withdrawn": len(r["withdrawn"]), "tokens": r["tokens"],
               "judge_tokens": r["judge_tokens"]}
        t.update(row)
        t[f"passes_{r['passes']}"] += 1
        print(f"{r['pair']:5} {row['first']:5} {row['first_bad']:4} {r['passes']:4} "
              f"{row['accepted']:4} {acc_bad:7} {row['pending']:4} {pend_bad:8} "
              f"{row['withdrawn']:9} {r['tokens']:7}")
    (out_dir / "summary.json").write_text(json.dumps(dict(t), indent=2))
    print(f"\ntotals: {dict(sorted(t.items()))}")
    print("\n== Accepted rewrites the judge still flags")
    for r in results:
        for a in r.get("accepted", []):
            if a["judge"]:
                print(f"  {r['pair']} {a['id']}: {a['text']}\n      judge: {a['judge']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["isolated", "loop"])
    parser.add_argument("--run", required=True)
    parser.add_argument("--gap-run", default="run4")
    parser.add_argument("--judge", choices=["anthropic", "openai"], default="anthropic")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.ERROR)
    out_dir = CRITIC_DIR / args.mode / args.run
    if args.mode == "isolated":
        isolated(out_dir)
    else:
        loop(out_dir, args.gap_run, args.judge)


if __name__ == "__main__":
    main()
