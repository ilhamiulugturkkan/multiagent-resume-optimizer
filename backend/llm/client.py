import logging, os, re, threading, time
from dataclasses import dataclass
import anthropic
from pydantic import BaseModel, ValidationError

log = logging.getLogger("llm")

MODELS = {
    "fast": os.getenv("MODEL_FAST", "claude-haiku-5-5"),
    "strong": os.getenv("MODEL_STRONG", "claude-sonnet-5-5"),
    "judge": os.getenv("MODEL_JUDGE", "claude-opus-5-5"),  # evals only: a different model grades
}
# USD per million tokens (input, output)
PRICES = {"fast": (0.1, 0.5), "strong": (2.0, 10.0), "judge": (4.0, 20.0)}
# Per attempt: a stuck connection can't hold a worker forever. Long enough for a full reply.
TIMEOUT = anthropic.Timeout(300.0, connect=10.0)  # the SDK's own type, whatever HTTP library it uses


TOKEN_CEILING = 200_000  # per run


def wrap_input(kind: str, text: str) -> str:
    """The input inside <kind> tags. A <kind> or </kind> written in the text itself is defused,
    so a resume or job post can't close the tag and continue as if it were our prompt."""
    text = re.sub(rf"<(?=\s*/?\s*{re.escape(kind)}\b)", "‹", text, flags=re.IGNORECASE)
    return f"<{kind}>\n{text}\n</{kind}>"


class BudgetExceeded(Exception):
    pass


@dataclass
class Spend:
    """What one agent has used so far in this client's run."""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, tier: str, tin: int, tout: int) -> None:
        p_in, p_out = PRICES[tier]
        self.input_tokens += tin
        self.output_tokens += tout
        self.cost_usd += tin * p_in / 1e6 + tout * p_out / 1e6


class LLMClient:
    def __init__(self, token_ceiling: int = TOKEN_CEILING):
        self._api = anthropic.Anthropic(max_retries=3, timeout=TIMEOUT)
        self.token_ceiling = token_ceiling
        self.tokens_used = 0
        self.tokens_by_agent: dict[str, int] = {}
        self.spent: dict[str, Spend] = {}  # agent -> tokens in and out, and their cost
        self._lock = threading.Lock()  # graph nodes in one superstep call from parallel threads

    def call(self, agent_name: str, system: str, user_text: str,
             response_model: type[BaseModel], tier: str = "fast", input_kind: str = "input") -> BaseModel:
        
        if self.tokens_used >= self.token_ceiling:
            raise BudgetExceeded(f"{self.tokens_used} tokens used this run")
        model = MODELS[tier]

        for attempt in (1, 2):
            start, reply = time.time(), None
            try:
                reply = self._api.messages.parse(
                    # Thinking is on by default and its tokens count toward max_tokens;
                    # 4096 truncated the JSON of longer resumes. A cap, not a charge.
                    model=model, max_tokens=16000, system=system,
                    messages=[{"role": "user", "content": wrap_input(input_kind, user_text)}],
                    output_format=response_model,
                )
                if reply.parsed_output is None:
                    raise ValueError("no parsed output")
                self._log(agent_name, tier, model, reply.usage, start, ok=True)
                self._count(agent_name, tier, reply.usage)
                return reply.parsed_output
            except (ValidationError, ValueError):
                usage = getattr(reply, "usage", None)  # an unusable reply is still billed
                self._log(agent_name, tier, model, usage, start, ok=False)
                if usage:
                    self._count(agent_name, tier, usage)
                if attempt == 2:
                    raise

    def _count(self, agent, tier, usage):
        n = usage.input_tokens + usage.output_tokens
        with self._lock:
            self.tokens_used += n
            self.tokens_by_agent[agent] = self.tokens_by_agent.get(agent, 0) + n
            self.spent.setdefault(agent, Spend()).add(tier, usage.input_tokens, usage.output_tokens)

    def _log(self, agent, tier, model, usage, start, ok):
        tin = usage.input_tokens if usage else 0
        tout = usage.output_tokens if usage else 0
        p_in, p_out = PRICES[tier]
        log.info("llm call", extra={  # fields, so logs can be searched by them
            "agent": agent, "model": model, "ok": ok,
            "input_tokens": tin, "output_tokens": tout,
            "latency_s": round(time.time() - start, 2),
            "cost_usd": round(tin * p_in / 1e6 + tout * p_out / 1e6, 6),
        })

class FakeLLMClient:
    """Same call signature, no network. Tests give it canned objects per agent: one
    object, returned on every call, or a list, returned one per call in order."""
    def __init__(self, responses: dict[str, BaseModel | list[BaseModel]],
                 tokens_per_call: tuple[int, int] = (0, 0)):
        self.responses = responses
        self.calls: list[str] = []
        self.tokens_per_call = tokens_per_call  # (in, out), counted like real usage
        self.spent: dict[str, Spend] = {}

    def call(self, agent_name, system, user_text, response_model,
             tier="fast", input_kind="input"):
        self.calls.append(agent_name)
        if any(self.tokens_per_call):
            self.spent.setdefault(agent_name, Spend()).add(tier, *self.tokens_per_call)
        response = self.responses[agent_name]
        if isinstance(response, list):
            response = response.pop(0)
        return response.model_copy(deep=True)