import operator
from typing import Annotated, TypedDict

from backend.schemas import (
    AssembledResume, CritiqueIssue, CritiqueReport, GapReport, JobPosting, Resume, RewriteResult,
)


class PipelineState(TypedDict, total=False):
    # inputs
    resume_source: str | bytes  # PDF path or raw bytes
    job_description: str
    # written by nodes, one key each
    resume: Resume
    job: JobPosting
    gap: GapReport
    rewrites: RewriteResult  # current version; the critic loop updates it
    dropped: list[str]  # rewriter drafts dropped by the text checks
    # critic loop
    passes: int  # critic calls so far
    to_review: list[str]  # rewrite ids for the next critic pass; unset = all
    open_issues: dict[str, list[CritiqueIssue]]  # rewrite id -> issues still open
    unjudged: list[str]  # ids the last pass gave no usable verdict
    reports: Annotated[list[CritiqueReport], operator.add]  # one per pass, appended
    withdrawn: Annotated[list[str], operator.add]  # rewrites the reviser gave up on
    # the same, with their text and the critic's issues, for the final report (plain dicts)
    refused: Annotated[list[dict], operator.add]
    # confirmation
    decisions: dict[str, bool]  # pending rewrite id -> approved by the user
    asked: list[dict]  # what the user was shown at the pause; keeps declined rewrites' text
    # final assembly
    assembled: AssembledResume  # final rewrites applied, reordered, with section order
    gap_final: GapReport  # the assembled resume scored again: the score after the run
