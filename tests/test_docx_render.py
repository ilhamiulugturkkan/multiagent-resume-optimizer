"""The DOCX renderer: everything comes back out, in order, with ATS-safe structure."""
import io

import pytest
from docx import Document

from backend.assembly.docx_render import render_docx
from backend.assembly.reorder import section_order
from backend.schemas import (
    AssembledResume, BulletPoint, ContactInfo, EducationEntry, ExperienceEntry, ProjectEntry,
    Resume, Summary,
)
from backend.schemas.assign_ids import assign_resume_ids


@pytest.fixture
def resume():
    return assign_resume_ids(Resume(
        name="Jane Doe",
        contact_info=ContactInfo(email="jane@example.com", phone="555-0100",
                                 github_url="https://github.com/janedoe"),
        summary=Summary(text="Data engineer who builds pipelines."),
        experience=[ExperienceEntry(company="Acme", title="Data Engineer", start_date="Jan 2023",
                                    end_date="Present",
                                    bullet_points=[BulletPoint(text="Built ETL in Python"),
                                                   BulletPoint(text="Cut costs 10%")])],
        education=[EducationEntry(institution="UMD", degree="BS", field_of_study="CS", gpa=3.8,
                                  end_date="May 2022",
                                  bullet_points=[BulletPoint(text="Databases coursework")])],
        projects=[ProjectEntry(name="Optimizer", description="resume tool",
                               bullet_points=[BulletPoint(text="Built a FastAPI service")])],
        skills=[BulletPoint(text="Python"), BulletPoint(text="SQL")],
        awards=[BulletPoint(text="Dean's List")]))


def render(resume, sections=None):
    a = AssembledResume(resume=resume, sections=sections or section_order(resume))
    return Document(io.BytesIO(render_docx(a)))


def lines(doc):
    return [p.text for p in doc.paragraphs]


def test_every_part_of_the_resume_comes_back_in_order(resume):
    doc = render(resume, ["summary", "experience", "education", "projects", "skills",
                          "certifications", "languages", "awards", "publications"])
    assert lines(doc) == [
        "Jane Doe",
        "jane@example.com | 555-0100 | https://github.com/janedoe",
        "Summary", "Data engineer who builds pipelines.",
        "Experience", "Data Engineer, Acme\tJan 2023 – Present",
        "Built ETL in Python", "Cut costs 10%",
        "Education", "BS in CS, UMD, GPA 3.8\tMay 2022", "Databases coursework",
        "Projects", "Optimizer — resume tool", "Built a FastAPI service",
        "Skills", "Python, SQL",
        "Awards", "Dean's List",
    ]


def test_sections_follow_the_assembled_order(resume):
    doc = render(resume, ["summary", "education", "experience", "projects", "skills",
                          "certifications", "languages", "awards", "publications"])
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings == ["Summary", "Education", "Experience", "Projects", "Skills", "Awards"]


def test_empty_sections_are_skipped(resume):
    resume.summary, resume.projects, resume.awards = None, [], []
    assert "Summary" not in lines(render(resume)) and "Projects" not in lines(render(resume))


def test_structure_is_ats_safe(resume):
    doc = render(resume)
    assert doc.tables == [] and len(doc.inline_shapes) == 0  # no tables, no images
    assert all(not p.text for s in doc.sections for p in s.header.paragraphs + s.footer.paragraphs)
    bullets = [p.text for p in doc.paragraphs if p.style.name == "List Bullet"]
    assert bullets == ["Built ETL in Python", "Cut costs 10%", "Databases coursework",
                       "Built a FastAPI service", "Dean's List"]  # real Word bullets
    assert not any(p.text.startswith(("•", "-", "*")) for p in doc.paragraphs)
    assert doc.paragraphs[0].text == "Jane Doe" and "jane@example.com" in doc.paragraphs[1].text


def test_name_and_contact_are_centered(resume):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    doc = render(resume)
    assert [p.alignment for p in doc.paragraphs[:2]] == [WD_ALIGN_PARAGRAPH.CENTER] * 2


def test_dates_are_omitted_when_missing(resume):
    resume.experience[0].start_date = resume.experience[0].end_date = None
    assert "Data Engineer, Acme" in lines(render(resume))


def test_renders_the_sample_resume_without_errors(sample_resume):
    r = assign_resume_ids(sample_resume)
    doc = render(r)
    texts = "\n".join(lines(doc))
    for b in [b for e in r.experience + r.education + r.projects for b in e.bullet_points]:
        assert b.text in texts


def test_exact_line_heights_never_clip_larger_text(resume):
    from docx.shared import Pt
    doc = render(resume)
    for p in doc.paragraphs:
        size = max((r.font.size for r in p.runs if r.font.size), default=None) \
            or p.style.font.size or doc.styles["Normal"].font.size
        height = p.paragraph_format.line_spacing or p.style.paragraph_format.line_spacing
        if isinstance(height, Pt.__mro__[1]):  # a length: exact height
            assert height >= size, p.text
