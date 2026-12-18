from dataclasses import dataclass

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from backend.agents.gap_analyzer import analyze_gaps
from backend.agents.job_analyst import extract_job_posting
from backend.agents.resume_parser import parse_resume
from backend.agents.rewriter import rewrite_resume
from backend.graph.state import PipelineState
from backend.llm.client import FakeLLMClient, LLMClient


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


def build_graph():
    g = StateGraph(PipelineState, context_schema=PipelineContext)
    g.add_node("parser", parser_node)
    g.add_node("job_analyst", job_analyst_node)
    g.add_node("gap_analyzer", gap_analyzer_node)
    g.add_node("rewriter", rewriter_node)

    g.add_edge(START, "parser")  # two edges from START: both run in parallel
    g.add_edge(START, "job_analyst")
    g.add_edge(["parser", "job_analyst"], "gap_analyzer")  # waits for both
    g.add_edge("gap_analyzer", "rewriter")
    g.add_edge("rewriter", END)
    return g.compile()
