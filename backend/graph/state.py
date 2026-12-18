from typing import TypedDict

from backend.schemas import GapReport, JobPosting, Resume, RewriteResult


class PipelineState(TypedDict, total=False):
    # inputs
    resume_source: str | bytes  # PDF path or raw bytes
    job_description: str
    # written by nodes, one key each
    resume: Resume
    job: JobPosting
    gap: GapReport
    rewrites: RewriteResult
    dropped: list[str]  # rewriter drafts dropped by the text checks
