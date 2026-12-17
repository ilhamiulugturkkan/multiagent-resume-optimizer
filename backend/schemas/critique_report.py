from typing import Literal

from pydantic import BaseModel


# LLM output. No defaults: the model omits optional fields.
class CritiqueIssue(BaseModel):
    words: str  # exact words at fault; for dropped_fact, the source words now missing
    type: Literal["fabrication", "embellishment", "keyword_stuffing", "dropped_fact"]
    suggested_fix: str


class RewriteVerdict(BaseModel):
    rewrite_id: str
    reason: str  # before issues, so the model reasons first
    issues: list[CritiqueIssue]  # empty means the rewrite passes


class Critique(BaseModel):
    verdicts: list[RewriteVerdict]


# Code builds this from the checked Critique. Rewrites not listed passed.
class CritiqueReport(BaseModel):
    flagged: list[RewriteVerdict] = []
    unjudged_ids: list[str] = []  # the critic skipped them even after a retry; treated as flagged

    @property
    def verdict(self) -> Literal["pass", "revise"]:
        return "revise" if self.flagged or self.unjudged_ids else "pass"
