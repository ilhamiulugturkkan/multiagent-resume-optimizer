import logging
from dataclasses import dataclass

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from backend.agents.critic import MAX_PASSES, critique, finish_review
from backend.agents.gap_analyzer import analyze_gaps
from backend.agents.job_analyst import extract_job_posting
from backend.agents.resume_parser import parse_resume
from backend.agents.rewriter import (
    _bullet_texts, apply_revisions, apply_rewrites, revise_rewrites, rewrite_resume,
)
from backend.assembly.reorder import reorder, section_order
from backend.graph.state import PipelineState
from backend.llm.client import FakeLLMClient, LLMClient
from backend.schemas import (
    AssembledResume, CritiqueIssue, CritiqueReport, GapReport, JobPosting, PendingRewrite, Resume,
    RewriteResult,
)

logger = logging.getLogger(__name__)

# Types a checkpoint may rebuild when loaded; any other type is refused.
STATE_TYPES = [Resume, JobPosting, GapReport, RewriteResult, CritiqueReport, CritiqueIssue,
               AssembledResume]


def checkpoint_serde() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=STATE_TYPES)


@dataclass
class PipelineContext:
    """Per-run dependencies. Not state: never checkpointed."""
    llm: LLMClient | FakeLLMClient


# Nodes: read the state, call one agent, return only the keys they write.

def parser_node(state: PipelineState, runtime: Runtime[PipelineContext]):
    return {"resume": parse_resume(state["resume_source"], runtime.context.llm)}


def job_analyst_node(state: PipelineState, runtime: Runtime[PipelineContext]):
    return {"job": extract_job_posting(state["job_description"], runtime.context.llm)}


def gap_analyzer_node(state: PipelineState, runtime: Runtime[PipelineContext]):
    return {"gap": analyze_gaps(state["resume"], state["job"], runtime.context.llm)}


def rewriter_node(state: PipelineState, runtime: Runtime[PipelineContext]):
    rewrites, dropped = rewrite_resume(state["resume"], state["job"], state["gap"],
                                       runtime.context.llm)
    return {"rewrites": rewrites, "dropped": dropped}


# ---- critic loop (review subgraph): critic -> (revise -> critic)* -> finalize ----

def critic_node(state: PipelineState, runtime: Runtime[PipelineContext]):
    ids = state.get("to_review")
    rewrites = [rb for rb in state["rewrites"].all_rewrites() if ids is None or rb.id in ids]
    report = critique(rewrites, state["resume"], state["job"], runtime.context.llm)
    reviewed = {rb.id for rb in rewrites}
    open_issues = {i: v for i, v in state.get("open_issues", {}).items() if i not in reviewed}
    open_issues |= {v.rewrite_id: v.issues for v in report.flagged}
    return {"reports": [report], "passes": state.get("passes", 0) + 1,
            "open_issues": open_issues, "unjudged": report.unjudged_ids}


def route_after_critic(state: PipelineState) -> str:
    done = not state["open_issues"] and not state["unjudged"]
    return "finalize" if done or state["passes"] >= MAX_PASSES else "revise"


def revise_node(state: PipelineState, runtime: Runtime[PipelineContext]):
    open_issues = state["open_issues"]
    current = {rb.id: rb for rb in state["rewrites"].all_rewrites()}
    draft = revise_rewrites([(current[i], issues) for i, issues in open_issues.items()],
                            state["resume"], state["job"], runtime.context.llm)
    rewrites, revised, withdrawn = apply_revisions(
        state["rewrites"], draft, set(open_issues), state["resume"], state["job"])
    refused = [{"rewrite_id": i, "new_text": current[i].new_text,
                "source_bullet_ids": current[i].source_bullet_ids,
                "issues": [{"type": x.type, "words": x.words} for x in open_issues[i]]}
               for i in sorted(withdrawn)]
    return {"rewrites": rewrites, "withdrawn": sorted(withdrawn), "refused": refused,
            "open_issues": {i: v for i, v in open_issues.items() if i not in withdrawn},
            "to_review": sorted(revised | set(state["unjudged"]))}


def finalize_node(state: PipelineState):
    return {"rewrites": finish_review(state["rewrites"], state["open_issues"],
                                      set(state["unjudged"]))}


# ---- confirmation: the user approves or rejects each pending rewrite ----

def pending_view(p: PendingRewrite, sources: dict[str, str]) -> dict:
    """What the user sees for one pending rewrite. Plain dicts: it goes to a UI."""
    why = [f"adds terms your resume doesn't state: {', '.join(p.new_terms)}"] if p.new_terms else []
    why += [f"adds numbers: {', '.join(p.new_numbers)}"] if p.new_numbers else []
    why += [f'critic, {i.type}: "{i.words}"' for i in p.critic_issues]
    return {"rewrite_id": p.rewrite.id, "new_text": p.rewrite.new_text,
            "sources": [sources[i] for i in p.rewrite.source_bullet_ids], "why": why}


def confirm_node(state: PipelineState):
    result = state["rewrites"]
    if not result.needs_confirmation:
        return {}  # nothing to ask: no pause
    sources = _bullet_texts(state["resume"])
    # Pauses the run here. On resume the node starts over and interrupt() returns the answer:
    # Command(resume={"decisions": {rewrite_id: bool}}). The envelope keeps the dict non-empty;
    # LangGraph reads an empty dict as a map of interrupt ids, not as an answer.
    asked = [pending_view(p, sources) for p in result.needs_confirmation]
    answer = interrupt({"pending": asked})
    chosen = answer.get("decisions") if isinstance(answer, dict) else None
    chosen = chosen if isinstance(chosen, dict) else {}
    decisions = {p.rewrite.id: chosen.get(p.rewrite.id) is True  # unanswered = rejected
                 for p in result.needs_confirmation}
    approved = [p.rewrite for p in result.needs_confirmation if decisions[p.rewrite.id]]
    return {"rewrites": RewriteResult(rewritten_bullets=result.rewritten_bullets + approved),
            "decisions": decisions, "asked": asked}


# ---- final assembly ----

def assemble_node(state: PipelineState):
    """The final resume: confirmed rewrites applied, reordered for the job, sections ordered."""
    final = state["rewrites"].rewritten_bullets  # after confirm: accepted + approved
    resume = reorder(apply_rewrites(state["resume"], final), state["job"], state["gap"], final)
    return {"assembled": AssembledResume(resume=resume, sections=section_order(resume))}


def rescore_node(state: PipelineState, runtime: Runtime[PipelineContext]):
    """Score the resume the user downloads. Nothing applied: same resume, same score, no call."""
    if not state["rewrites"].rewritten_bullets:
        return {"gap_final": state["gap"]}
    try:
        return {"gap_final": analyze_gaps(state["assembled"].resume, state["job"], runtime.context.llm)}
    except Exception:  # the resume is finished: a missing score must not cost the user the download
        logger.exception("final score failed")
        return {}


def build_review_graph():
    """The critic loop as its own graph: a node in the pipeline, and runnable alone (evals)."""
    g = StateGraph(PipelineState, context_schema=PipelineContext)
    g.add_node("critic", critic_node)
    g.add_node("revise", revise_node)
    g.add_node("finalize", finalize_node)
    g.add_edge(START, "critic")
    g.add_conditional_edges("critic", route_after_critic, ["revise", "finalize"])
    g.add_edge("revise", "critic")  # the loop
    g.add_edge("finalize", END)
    return g.compile()


def build_graph(checkpointer: BaseCheckpointSaver | None = None):
    """With a checkpointer, state is saved after every superstep; runs need a thread_id.
    A run with pending rewrites pauses at confirm, so it needs one too."""
    g = StateGraph(PipelineState, context_schema=PipelineContext)
    g.add_node("parser", parser_node)
    g.add_node("job_analyst", job_analyst_node)
    g.add_node("gap_analyzer", gap_analyzer_node)
    g.add_node("rewriter", rewriter_node)
    g.add_node("review", build_review_graph())  # a subgraph is added like any node
    g.add_node("confirm", confirm_node)
    g.add_node("assemble", assemble_node)
    g.add_node("rescore", rescore_node)

    g.add_edge(START, "parser")  # two edges from START: both run in parallel
    g.add_edge(START, "job_analyst")
    g.add_edge(["parser", "job_analyst"], "gap_analyzer")  # waits for both
    g.add_edge("gap_analyzer", "rewriter")
    g.add_edge("rewriter", "review")
    g.add_edge("review", "confirm")
    g.add_edge("confirm", "assemble")
    g.add_edge("assemble", "rescore")
    g.add_edge("rescore", END)
    return g.compile(checkpointer=checkpointer)
