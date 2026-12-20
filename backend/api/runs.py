"""Runs: one graph thread each, executed in the background so requests return at once."""
import logging
import threading
import uuid
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Literal

from langgraph.types import Command

from backend.graph.pipeline import PipelineContext
from backend.graph.progress import describe
from backend.llm.client import FakeLLMClient, LLMClient
from backend.schemas import AssembledResume
from backend.text_extraction import TextExtractionError

logger = logging.getLogger(__name__)

Status = Literal["running", "awaiting_confirmation", "done", "failed"]
GENERIC_ERROR = "The run failed. Please try again."


@dataclass
class Run:
    id: str
    owner: str
    status: Status = "running"
    error: str | None = None
    events: list[dict] = field(default_factory=list)  # progress, appended while it executes


class RunManager:
    #Starts, tracks and resumes runs. The graph's checkpointer holds the pipeline state;
    
    # this holds what the graph doesn't know: who owns a run and whether it is executing.

    def __init__(self, graph, llm_factory: Callable[[], LLMClient | FakeLLMClient],
                 executor: Executor | None = None):
        self.graph = graph
        self.llm_factory = llm_factory
        self.executor = executor or ThreadPoolExecutor(max_workers=4)  # caps concurrent runs max 4.
        self._runs: dict[str, Run] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _config(run_id: str) -> dict:
        return {"configurable": {"thread_id": run_id}}

    def start(self, owner: str, resume_pdf: bytes, job_description: str) -> Run:
        run = Run(id=uuid.uuid4().hex, owner=owner)  # random: ids can't be guessed
        with self._lock:
            self._runs[run.id] = run
        self.executor.submit(self._execute, run,
                             {"resume_source": resume_pdf, "job_description": job_description})
        return run

    def get(self, run_id: str, owner: str) -> Run | None:
        run = self._runs.get(run_id)
        return run if run and run.owner == owner else None  # everyone gets their own run only

    def pending(self, run: Run) -> list[dict]:
        snapshot = self.graph.get_state(self._config(run.id))
        return [item for i in snapshot.interrupts for item in i.value["pending"]]

    def assembled(self, run: Run) -> AssembledResume:
        return self.graph.get_state(self._config(run.id)).values["assembled"]

    def decide(self, run: Run, decisions: dict[str, bool]) -> bool:
        """Resume a paused run. False if it isn't waiting, e.g. a second answer."""
        with self._lock:  # check and claim together: two answers can't both resume it
            if run.status != "awaiting_confirmation":
                return False
            run.status = "running"
        self.executor.submit(self._execute, run, Command(resume={"decisions": decisions}))
        return True

    def _execute(self, run: Run, graph_input) -> None:
        # A new client per call: its token ceiling is the budget. Resuming makes no LLM calls.
        context = PipelineContext(llm=self.llm_factory())
        try:
            # subgraphs=True also streams the nodes inside the review subgraph
            for _, chunk in self.graph.stream(graph_input, self._config(run.id), context=context,
                                              stream_mode="updates", subgraphs=True):
                for node, update in chunk.items():
                    if node in ("__interrupt__", "review"):  # the pause; the subgraph's total
                        continue
                    run.events.append({"node": node, "message": describe(node, update or {})})
        except TextExtractionError as e:  # the user's file: they can fix it
            run.status, run.error = "failed", str(e)
            return
        except Exception:
            logger.exception("run %s failed", run.id)  # details in logs, never to the client
            run.status, run.error = "failed", GENERIC_ERROR
            return
        snapshot = self.graph.get_state(self._config(run.id))
        run.status = "awaiting_confirmation" if snapshot.interrupts else "done"
