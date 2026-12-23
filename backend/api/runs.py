"""Runs: one graph thread each, executed in the background so requests return at once."""
import logging
from concurrent.futures import Executor, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Callable

from langgraph.types import Command

from backend.api.logs import run_id as log_run_id
from backend.api.store import Run, RunStore
from backend.assembly.draft import draft_view
from backend.assembly.report import run_report
from backend.agents.job_analyst import JobPostingInputError
from backend.graph.pipeline import PipelineContext
from backend.graph.progress import TokenMeter, describe, summarize
from backend.llm.client import FakeLLMClient, LLMClient
from backend.schemas import AssembledResume
from backend.text_extraction import TextExtractionError

logger = logging.getLogger(__name__)

GENERIC_ERROR = "The run failed. Please try again."
LOST_ERROR = "The run was interrupted before it started. Please start a new one."
REPEATED_ERROR = "The run was interrupted too many times. Please start a new one."
# Resumes after a restart. A run whose input kills the server would otherwise kill each new one.
MAX_RECOVERIES = 2


class RunManager:
    """Starts, tracks and resumes runs. Two stores, one thread_id (= run id):
    the graph's checkpointer holds the pipeline state; the RunStore holds owner, status, events."""

    def __init__(self, graph, store: RunStore, llm_factory: Callable[[], LLMClient | FakeLLMClient],
                 executor: Executor | None = None):
        self.graph = graph
        self.store = store
        self.llm_factory = llm_factory
        self.executor = executor or ThreadPoolExecutor(max_workers=4)  # caps concurrent runs

    @staticmethod
    def _config(run_id: str) -> dict:
        return {"configurable": {"thread_id": run_id}}

    def start(self, owner: str, resume_pdf: bytes, job_description: str) -> Run:
        run = self.store.create(owner)
        self.executor.submit(self._execute, run.id,
                             {"resume_source": resume_pdf, "job_description": job_description})
        return run

    def get(self, run_id: str, owner: str) -> Run | None:
        run = self.store.get(run_id)
        return run if run and run.owner == owner else None  # another user's run looks missing

    def pending(self, run_id: str) -> list[dict]:
        snapshot = self.graph.get_state(self._config(run_id))
        return [item for i in snapshot.interrupts for item in i.value["pending"]]

    def draft(self, run_id: str) -> dict:
        """The resume as it stands at the pause: accepted rewrites in, pending ones marked."""
        values = self.graph.get_state(self._config(run_id)).values
        return draft_view(values["resume"], values["rewrites"])

    def report(self, run_id: str) -> dict:
        """What a finished run did: scores, changes, refusals, decisions."""
        return run_report(self.graph.get_state(self._config(run_id)).values)

    def assembled(self, run_id: str) -> AssembledResume:
        return self.graph.get_state(self._config(run_id)).values["assembled"]

    def decide(self, run_id: str, decisions: dict[str, bool]) -> bool:
        """Resume a paused run. False if it isn't waiting, e.g. a second answer."""
        if not self.store.claim_for_answer(run_id, decisions):
            return False
        self.executor.submit(self._execute, run_id, Command(resume={"decisions": decisions}))
        return True

    def delete(self, run: Run) -> bool:
        """False while running: the graph would write new checkpoints after we deleted them."""
        if run.status == "running":
            return False
        self._forget(run.id)
        return True

    def cleanup(self, retention: timedelta, now: datetime | None = None) -> int:
        """Delete runs older than the retention window, with their resumes. Returns how many."""
        now = now or datetime.now(timezone.utc)
        old = self.store.created_before(now - retention)
        for run_id in old:
            self._forget(run_id)
        self.store.prune_usage((now - timedelta(days=2)).date().isoformat())  # past quota days
        return len(old)

    def _forget(self, run_id: str) -> None:
        self.graph.checkpointer.delete_thread(run_id)  # the resume and job text live here
        self.store.delete(run_id)

    def recover(self) -> None:
        """After a restart, runs still marked running were cut off. Their checkpoints say where."""
        for run in self.store.unfinished():
            snapshot = self.graph.get_state(self._config(run.id))
            if not snapshot.values:  # died before the first checkpoint: the inputs are gone
                self.store.set_status(run.id, "failed", LOST_ERROR)
            elif snapshot.interrupts and run.decisions is None:  # at the pause, not yet answered
                self.store.set_status(run.id, "awaiting_confirmation")
            elif not snapshot.next:  # finished; only the status update was lost
                self.store.set_status(run.id, "done")
            elif self.store.add_recovery(run.id) > MAX_RECOVERIES:  # counted before it runs again
                logger.warning("run %s failed: interrupted %d times", run.id, MAX_RECOVERIES + 1)
                self.store.set_status(run.id, "failed", REPEATED_ERROR)
                continue
            elif snapshot.interrupts:  # the saved answer, applied
                self.executor.submit(self._execute, run.id,
                                     Command(resume={"decisions": run.decisions}))
            else:  # None: continue from the last checkpoint, finished nodes aren't rerun
                self.executor.submit(self._execute, run.id, None)
            logger.info("recovered run %s", run.id)

    def _charge_rest(self, run_id: str, meter: TokenMeter | None) -> None:
        """A step that failed midway still spent tokens: count them in the run's total."""
        try:
            if meter and any((rest := meter.rest())[k] for k in ("input", "output")):
                self.store.add_tokens(run_id, rest)
        except Exception:
            logger.exception("counting a failed run's tokens failed")  # the status matters more

    def _execute(self, run_id: str, graph_input) -> None:
        # Everything inside the try: an executor swallows exceptions, so one escaping here
        # would leave the run "running" forever with nothing logged.
        token = log_run_id.set(run_id)  # every log line from this run carries its id
        meter = None
        try:
            # A new client per call, starting from what the run already used: the token ceiling
            # covers the whole run, restarts included.
            llm = self.llm_factory()
            if run := self.store.get(run_id):
                llm.tokens_used = run.input_tokens + run.output_tokens
            context = PipelineContext(llm=llm)
            meter = TokenMeter(context.llm)
            # subgraphs=True also streams the nodes inside the review subgraph
            for _, chunk in self.graph.stream(graph_input, self._config(run_id), context=context,
                                              stream_mode="updates", subgraphs=True):
                for node, update in chunk.items():
                    if node in ("__interrupt__", "review"):  # the pause; the subgraph's total
                        continue
                    update = update or {}
                    self.store.add_event(run_id, node, describe(node, update), summarize(node, update),
                                         meter.take(node))
            snapshot = self.graph.get_state(self._config(run_id))
            self.store.set_status(run_id, "awaiting_confirmation" if snapshot.interrupts else "done")
        except (TextExtractionError, JobPostingInputError) as e:  # the user's input: fixable
            self._charge_rest(run_id, meter)
            self.store.set_status(run_id, "failed", str(e))
        except Exception:
            logger.exception("run failed")  # details in logs, never to the client
            self._charge_rest(run_id, meter)
            self.store.set_status(run_id, "failed", GENERIC_ERROR)
        finally:
            log_run_id.reset(token)  # the worker thread runs other runs next
