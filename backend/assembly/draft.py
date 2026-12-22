"""The resume as the user reviews it at the pause: accepted rewrites applied, pending ones
marked on the text they would replace. Plain dicts: it goes to a UI."""
from backend.agents.rewriter import _bullet_texts, apply_rewrites
from backend.assembly.docx_render import HEADINGS, contact_line
from backend.assembly.reorder import LISTS, section_order
from backend.schemas import Resume, RewriteResult
from backend.schemas.resume import BulletPoint


def _replaced(source_ids: list[str]) -> list[str]:
    """A summary rewrite replaces only the summary; the bullets it draws on stay."""
    return ["summary"] if "summary" in source_ids else source_ids


def _dates(start: str | None, end: str | None) -> str | None:
    return " – ".join(d for d in (start, end) if d) or None


def draft_view(resume: Resume, result: RewriteResult) -> dict:
    texts = _bullet_texts(resume)
    out = apply_rewrites(resume, result.rewritten_bullets)
    # a merge keeps the id of one source, so every source id points at the same marks
    was = {s: [texts[i] for i in _replaced(rb.source_bullet_ids)]
           for rb in result.rewritten_bullets for s in _replaced(rb.source_bullet_ids)}
    pending = {}
    for p in result.needs_confirmation:
        ids = _replaced(p.rewrite.source_bullet_ids)
        pending |= {s: (p.rewrite.id, " ".join(texts[i] for i in ids)) for s in ids}

    shown_pending: set[str] = set()

    def bullet(b: BulletPoint) -> dict | None:
        if b.id in pending:
            rid, original = pending[b.id]
            if rid in shown_pending:  # the other sources of a pending merge: shown once
                return None
            shown_pending.add(rid)
            return {"id": b.id, "text": original, "pending": rid}
        return {"id": b.id, "text": b.text} | ({"was": was[b.id]} if b.id in was else {})

    def bullets(items: list[BulletPoint]) -> list[dict]:
        return [d for b in items if (d := bullet(b))]

    sections = []
    for key in section_order(out):
        section: dict = {"key": key, "title": HEADINGS[key]}
        if key == "summary":
            if not out.summary:
                continue
            section["items"] = bullets([BulletPoint(id=out.summary.id, text=out.summary.text)])
        elif key == "experience":
            section["entries"] = [{"heading": e.title, "detail": e.company,
                                   "dates": _dates(e.start_date, e.end_date),
                                   "bullets": bullets(e.bullet_points)} for e in out.experience]
        elif key == "education":
            section["entries"] = [{
                "heading": e.degree + (f" in {e.field_of_study}" if e.field_of_study else ""),
                "detail": e.institution + (f", GPA {e.gpa:g}" if e.gpa is not None else ""),
                "dates": _dates(e.start_date, e.end_date),
                "bullets": bullets(e.bullet_points)} for e in out.education]
        elif key == "projects":
            section["entries"] = [{"heading": p.name, "detail": p.description or None, "dates": None,
                                   "bullets": bullets(p.bullet_points)} for p in out.projects]
        elif key in LISTS:
            section["items"] = bullets(getattr(out, key))
        if section.get("entries") or section.get("items"):
            sections.append(section)
    return {"name": out.name, "contact": contact_line(out), "sections": sections}
