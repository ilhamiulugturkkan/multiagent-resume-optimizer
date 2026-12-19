from typing import Literal

from pydantic import BaseModel

from .resume import Resume

Section = Literal["summary", "education", "experience", "projects", "skills",
                  "certifications", "languages", "awards", "publications"]


# Built by code after confirmation: the resume to render, and the order of its sections.
class AssembledResume(BaseModel):
    resume: Resume  # final rewrites applied, then reordered
    sections: list[Section]  # every section, in render order; empty ones are skipped
