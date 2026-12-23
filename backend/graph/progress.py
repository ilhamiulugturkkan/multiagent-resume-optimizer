"""Progress per streamed node update: a line for people and logs (describe), and the numbers
behind it for the frontend (summarize). Shared by the API stream and the demo."""
from backend.agents.rewriter import _bullet_texts
from backend.llm.client import Spend

# The LLM agents each node calls. A node not listed makes no LLM calls.
NODE_AGENTS = {"parser": ("resume_ocr_cleanup", "resume_parser"), "job_analyst": ("job_analyst",),
               "gap_analyzer": ("gap_analyzer",), "rewriter": ("rewriter",),
               "critic": ("critic",), "revise": ("rewriter_revise",), "rescore": ("gap_analyzer",)}


def describe(node: str, u: dict) -> str:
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
    if node == "rescore":
        return f"final score {u['gap_final'].match_score}" if "gap_final" in u else "final score unavailable"
    return ""


def summarize(node: str, u: dict) -> dict:
    """The numbers a frontend needs for one update. Counts only: never resume text."""
    if node == "parser":
        return {"bullets": len(_bullet_texts(u["resume"]))}
    if node == "job_analyst":
        j = u["job"]
        return {"requirements": len(j.must_have_skills) + len(j.nice_to_have_skills), "title": j.title}
    if node == "gap_analyzer":
        g = u["gap"]
        return {"score": g.match_score, "matched": len(g.matched_bullet_points),
                "weak": len(g.weak_bullet_points), "missing": len(g.missing_requirement_ids)}
    if node == "rewriter":
        return {"drafted": len(u["rewrites"].all_rewrites()), "dropped": len(u["dropped"])}
    if node == "critic":
        rep = u["reports"][0]
        return {"pass": u["passes"], "flagged": len(rep.flagged), "unjudged": len(rep.unjudged_ids)}
    if node == "revise":
        return {"revised": len(u["to_review"]), "withdrawn": len(u["withdrawn"])}
    if node == "finalize":
        r = u["rewrites"]
        return {"accepted": len(r.rewritten_bullets), "pending": len(r.needs_confirmation)}
    if node == "confirm":
        d = u.get("decisions", {})
        return {"approved": sum(d.values()), "rejected": len(d) - sum(d.values())}
    if node == "rescore":
        return {"score": u["gap_final"].match_score} if "gap_final" in u else {}
    return {}


class TokenMeter:
    """Splits a client's spend into what each step used. The critic runs up to three times;
    each pass is charged only what it added since the last one."""

    def __init__(self, llm):
        self.llm = llm
        self.charged: dict[str, Spend] = {}

    def _take(self, agents) -> dict:
        tin = tout = 0
        cost = 0.0
        for a in agents:
            now, before = self.llm.spent.get(a, Spend()), self.charged.get(a, Spend())
            tin += now.input_tokens - before.input_tokens
            tout += now.output_tokens - before.output_tokens
            cost += now.cost_usd - before.cost_usd
            self.charged[a] = Spend(now.input_tokens, now.output_tokens, now.cost_usd)
        return {"input": tin, "output": tout, "cost_usd": round(cost, 6)}

    def take(self, node: str) -> dict | None:
        """What this node's update used, or None if the node calls no LLM."""
        return self._take(NODE_AGENTS[node]) if node in NODE_AGENTS else None

    def rest(self) -> dict:
        """Everything not charged to a step yet: a step that failed midway."""
        return self._take(list(self.llm.spent))
