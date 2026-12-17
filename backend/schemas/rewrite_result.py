from pydantic import BaseModel, Field

from .critique_report import CritiqueIssue


# LLM output. No defaults: the model omits optional fields.
class DraftRewrite(BaseModel):
    source_bullet_ids: list[str] = Field(min_length=1)
    targets: list[str]
    new_text: str


class RewriteDraft(BaseModel):
    rewrites: list[DraftRewrite]


# Revise mode: only the text of a flagged rewrite can change; code keeps its id, sources and targets.
class RevisedRewrite(BaseModel):
    rewrite_id: str
    new_text: str


class RevisionDraft(BaseModel):
    revisions: list[RevisedRewrite]



# Code builds these from the LLM output. The model never sees them.

class RewrittenBullet(BaseModel):
    id: str = ""
    source_bullet_ids: list[str] = Field(min_length=1) # New text is based on these source bullet points
    new_text: str
    targets: list[str] = []  # To address target requirement


# Applied only if the user confirms: it adds terms or numbers its sources lack, or the
# critic still flagged it after the last pass.
class PendingRewrite(BaseModel):
    rewrite: RewrittenBullet
    new_terms: list[str] = []
    new_numbers: list[str] = []
    critic_issues: list[CritiqueIssue] = []


class RewriteResult(BaseModel):
    rewritten_bullets: list[RewrittenBullet]
    needs_confirmation: list[PendingRewrite] = []

    def all_rewrites(self) -> list[RewrittenBullet]:
        return self.rewritten_bullets + [p.rewrite for p in self.needs_confirmation]
