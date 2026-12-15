from typing import Literal

from pydantic import BaseModel, Field


# ---- What the gap analyzer's LLM returns ----
class Evidence(BaseModel):
    source_id: str     # a bullet id (exp0-b1, skill3, summary) or an entry id (exp0, edu0, proj0)
    explanation: str   # one sentence: how this item supports the requirement


class RequirementVerdict(BaseModel):
    requirement_id: str
    # evidence comes before status so the model finds support before it decides.
    # No default: a default makes the field optional in the JSON schema, and the model
    # then left it out of matched and weak verdicts (eval run 1).
    evidence: list[Evidence]
    status: Literal["matched", "weak", "missing"]


class GapAnalysis(BaseModel):
    """One verdict per job requirement. Code checks it and builds the GapReport."""
    verdicts: list[RequirementVerdict]


# ---- What the rest of the pipeline reads; built by code, never by the LLM ----
class CompareBulletPoint(BaseModel):
    source_id: str       # bullet or entry id, as in Evidence
    requirement_id: str
    evidence: str        # why this item matches the requirement


class GapReport(BaseModel):
    match_score: int = Field(ge=0, le=100)  # computed by code from the verdicts
    matched_bullet_points: list[CompareBulletPoint] = []
    weak_bullet_points: list[CompareBulletPoint] = []
    missing_requirement_ids: list[str] = []  # every requirement judged missing, in posting order
