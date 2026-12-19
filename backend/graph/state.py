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
    # confirmation
    decisions: dict[str, bool]  # pending rewrite id -> approved by the user
    # final assembly
    assembled: AssembledResume  # final rewrites applied, reordered, with section order
