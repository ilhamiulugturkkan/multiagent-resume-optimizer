"""What a finished run did, for the user: the score before and after and why, every change,
what was refused, and the user's decisions. Built from the run's state. Plain dicts: it goes
to a UI."""
from backend.agents.rewriter import _bullet_texts
from backend.assembly.draft import _replaced
from backend.schemas import GapReport

ISSUE = {"fabrication": "adds a fact", "embellishment": "claims more than you wrote",
         "keyword_stuffing": "stuffs in keywords", "dropped_fact": "drops a fact"}


def _statuses(gap: GapReport) -> dict[str, str]:
    out = {i: "missing" for i in gap.missing_requirement_ids}
    out |= {m.requirement_id: "weak" for m in gap.weak_bullet_points}
    out |= {m.requirement_id: "matched" for m in gap.matched_bullet_points}
    return out


def _why(gap: GapReport, requirement_id: str) -> list[str]:
    return [m.evidence for m in gap.matched_bullet_points + gap.weak_bullet_points
            if m.requirement_id == requirement_id]


def run_report(values: dict) -> dict:
    resume, job, gap = values["resume"], values["job"], values["gap"]
    final_gap = values.get("gap_final")  # runs finished before the rescore step have none
    texts = _bullet_texts(resume)
    before, after = _statuses(gap), _statuses(final_gap or gap)
    must = {r.id for r in job.must_have_skills}
    reqs = job.must_have_skills + job.nice_to_have_skills
    req_text = {r.id: r.text for r in reqs}
    decisions = values.get("decisions", {})

    requirements = [{"text": r.text, "kind": r.kind, "must": r.id in must,
                     "before": before.get(r.id, "missing"), "after": after.get(r.id, "missing"),
                     "why": _why(final_gap or gap, r.id)} for r in reqs]
    changes = [{"before": [texts[i] for i in _replaced(rb.source_bullet_ids)], "after": rb.new_text,
                "how": "approved" if decisions.get(rb.id) else "auto",
                "for": [req_text[t] for t in rb.targets if t in req_text]}
               for rb in values["rewrites"].rewritten_bullets]
    declined = [{"before": p["sources"], "rewrite": p["new_text"], "why": p["why"]}
                for p in values.get("asked", []) if decisions.get(p["rewrite_id"]) is False]
    withdrawn = [{"before": [texts[i] for i in _replaced(r["source_bullet_ids"]) if i in texts],
                  "rewrite": r["new_text"],
                  "why": [f'{ISSUE.get(x["type"], x["type"])}: "{x["words"]}"' for x in r["issues"]]}
                 for r in values.get("refused", [])]
    return {"score_before": gap.match_score,
            "score_after": final_gap.match_score if final_gap else None,
            "requirements": requirements, "changes": changes, "declined": declined,
            "withdrawn": withdrawn, "dropped": len(values.get("dropped", []))}
