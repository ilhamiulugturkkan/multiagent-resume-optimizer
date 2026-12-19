"""Render an AssembledResume as an ATS-safe DOCX.

ATS rules: one column; plain paragraphs (no tables, text boxes, images, or headers and
footers); Word's own heading and bullet styles; contact details in the body; dates
right-aligned with a tab stop, so the text still reads in order.
"""
import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from backend.schemas import AssembledResume, BulletPoint, Resume

FONT = "Calibri"
BODY_PT = 10
NAME_PT = 16
HEADING_PT = 11
LINE_PT = 11  # exact line height; Calibri's 'single' is ~12.2 pt at 10 pt text
HEADING_GAP_PT = 6  # space above a section heading
ENTRY_GAP_PT = 3  # space above a job, degree, or project line
MARGIN_IN = 0.5
PAGE_W_IN, PAGE_H_IN = 8.5, 11  # US Letter
HEADINGS = {"summary": "Summary", "education": "Education", "experience": "Experience",
            "projects": "Projects", "skills": "Skills", "certifications": "Certifications",
            "languages": "Languages", "awards": "Awards", "publications": "Publications"}
INLINE = {"skills", "languages"}  # short items: one comma-separated line, not bullets
BLACK = RGBColor(0, 0, 0)


def _style(doc: Document) -> None:
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(PAGE_W_IN), Inches(PAGE_H_IN)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(MARGIN_IN))

    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(BODY_PT)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = Pt(LINE_PT)  # a length means 'exactly'

    h = doc.styles["Heading 1"]
    h.font.name, h.font.size, h.font.bold, h.font.color.rgb = FONT, Pt(HEADING_PT), True, BLACK
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        h.element.rPr.rFonts.attrib.pop(qn(attr), None)  # a theme font would override FONT
    h.paragraph_format.space_before = Pt(HEADING_GAP_PT)
    h.paragraph_format.space_after = Pt(2)
    h.paragraph_format.line_spacing = Pt(HEADING_PT + 2)  # exact heights clip larger text
    h.paragraph_format.keep_with_next = True

    b = doc.styles["List Bullet"]
    b.font.name, b.font.size = FONT, Pt(BODY_PT)
    b.paragraph_format.space_after = Pt(0)
    b.paragraph_format.line_spacing = Pt(LINE_PT)


def _rule_below(paragraph) -> None:
    """A thin line under a heading: paragraph formatting, not a drawing or table."""
    border = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "000000")):
        bottom.set(qn(k), v)
    border.append(bottom)
    paragraph._p.get_or_add_pPr().append(border)


def _dates(start: str | None, end: str | None) -> str:
    return " – ".join(d for d in (start, end) if d)


def _entry_line(doc: Document, left: str, right: str = "", italic: str = "") -> None:
    """Bold entry line; dates right-aligned on the same line with a tab stop."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(ENTRY_GAP_PT)
    p.paragraph_format.keep_with_next = True
    width = Inches(PAGE_W_IN - 2 * MARGIN_IN)
    p.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    p.add_run(left).bold = True
    if italic:
        p.add_run(f" — {italic}").italic = True
    if right:
        p.add_run(f"\t{right}")


def _bullets(doc: Document, items: list[BulletPoint]) -> None:
    for b in items:
        doc.add_paragraph(b.text, style="List Bullet")


def _section(doc: Document, name: str, r: Resume) -> None:
    if name == "summary":
        if r.summary:
            doc.add_paragraph(r.summary.text)
    elif name == "experience":
        for e in r.experience:
            _entry_line(doc, f"{e.title}, {e.company}", _dates(e.start_date, e.end_date))
            _bullets(doc, e.bullet_points)
    elif name == "education":
        for e in r.education:
            degree = e.degree + (f" in {e.field_of_study}" if e.field_of_study else "")
            left = f"{degree}, {e.institution}" + (f", GPA {e.gpa:g}" if e.gpa is not None else "")
            _entry_line(doc, left, _dates(e.start_date, e.end_date))
            _bullets(doc, e.bullet_points)
    elif name == "projects":
        for p in r.projects:
            _entry_line(doc, p.name, italic=p.description)
            _bullets(doc, p.bullet_points)
    elif name in INLINE:
        doc.add_paragraph(", ".join(b.text for b in getattr(r, name)))
    else:
        _bullets(doc, getattr(r, name))


def _has(r: Resume, name: str) -> bool:
    return bool(r.summary) if name == "summary" else bool(getattr(r, name))


def contact_line(r: Resume) -> str:
    c = r.contact_info
    return " | ".join(v for v in (c.email, c.phone, c.linkedin_url, c.github_url,
                                  c.portfolio_url) if v)


def render_docx(assembled: AssembledResume) -> bytes:
    r = assembled.resume
    doc = Document()
    _style(doc)
    doc.core_properties.title = f"{r.name} resume"
    doc.core_properties.author = r.name

    name = doc.add_paragraph()
    name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name.paragraph_format.line_spacing = Pt(NAME_PT + 4)
    run = name.add_run(r.name)
    run.bold, run.font.size = True, Pt(NAME_PT)
    if line := contact_line(r):
        doc.add_paragraph(line).alignment = WD_ALIGN_PARAGRAPH.CENTER

    for section in assembled.sections:
        if not _has(r, section):
            continue
        heading = doc.add_heading(HEADINGS[section], level=1)
        _rule_below(heading)
        _section(doc, section, r)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
