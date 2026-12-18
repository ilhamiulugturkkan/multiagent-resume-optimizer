from dataclasses import dataclass

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from backend.agents.critic import MAX_PASSES, critique, finish_review
from backend.agents.gap_analyzer import analyze_gaps
from backend.agents.job_analyst import extract_job_posting
from backend.agents.resume_parser import parse_resume
from backend.agents.rewriter import apply_revisions, revise_rewrites, rewrite_resume
from backend.graph.state import PipelineState
from backend.llm.client import FakeLLMClient, LLMClient
from backend.schemas import (
    CritiqueIssue, CritiqueReport, GapReport, JobPosting, Resume, RewriteResult,
)

# Types a checkpoint may rebuild when loaded; any other type is refused.
STATE_TYPES = [Resume, JobPosting, GapReport, RewriteResult, CritiqueReport, CritiqueIssue]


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


# ---- critic loop: critic -> (revise -> critic)* -> finalize ----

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
    return {"rewrites": rewrites, "withdrawn": sorted(withdrawn),
            "open_issues": {i: v for i, v in open_issues.items() if i not in withdrawn},
            "to_review": sorted(revised | set(state["unjudged"]))}


def finalize_node(state: PipelineState):
    return {"rewrites": finish_review(state["rewrites"], state["open_issues"],
                                      set(state["unjudged"]))}


def build_graph(checkpointer: BaseCheckpointSaver | None = None):
    """With a checkpointer, state is saved after every superstep; runs need a thread_id."""
    g = StateGraph(PipelineState, context_schema=PipelineContext)
    g.add_node("parser", parser_node)
    g.add_node("job_analyst", job_analyst_node)
    g.add_node("gap_analyzer", gap_analyzer_node)
    g.add_node("rewriter", rewriter_node)
    g.add_node("critic", critic_node)
    g.add_node("revise", revise_node)
    g.add_node("finalize", finalize_node)

    g.add_edge(START, "parser")  # two edges from START: both run in parallel
    g.add_edge(START, "job_analyst")
    g.add_edge(["parser", "job_analyst"], "gap_analyzer")  # waits for both
    g.add_edge("gap_analyzer", "rewriter")
    g.add_edge("rewriter", "critic")
    g.add_conditional_edges("critic", route_after_critic, ["revise", "finalize"])
    g.add_edge("revise", "critic")  # the loop
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)
