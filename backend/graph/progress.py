"""Progress lines: one per streamed node update. Shared by the API stream and the demo."""
from backend.agents.rewriter import _bullet_texts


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
    return ""
