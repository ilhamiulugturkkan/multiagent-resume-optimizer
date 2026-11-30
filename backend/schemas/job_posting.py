from pydantic import BaseModel
from typing import Literal

class SkillBulletPoint(BaseModel):
    id: str = ""
    kind: Literal["hard", "soft"]
    text: str


class JobPosting(BaseModel):
    title: str
    company: str
    location: str | None = None
    seniority_level: str | None = None
    must_have_skills: list[SkillBulletPoint] = [] # includes experience, education, and skills requirements
    nice_to_have_skills: list[SkillBulletPoint] = []
    keywords: list[str] = []