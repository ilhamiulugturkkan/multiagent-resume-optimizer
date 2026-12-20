import logging, os, threading, time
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


class BudgetExceeded(Exception):
    pass


class LLMClient:
    def __init__(self, token_ceiling: int = 200_000):
        self._api = anthropic.Anthropic(max_retries=3, timeout=TIMEOUT)
        self.token_ceiling = token_ceiling
        self.tokens_used = 0
        self.tokens_by_agent: dict[str, int] = {}
        self._lock = threading.Lock()  # graph nodes in one superstep call from parallel threads

    def call(self, agent_name: str, system: str, user_text: str,
             response_model: type[BaseModel], tier: str = "fast", input_kind: str = "input") -> BaseModel:
        
        if self.tokens_used >= self.token_ceiling:
            raise BudgetExceeded(f"{self.tokens_used} tokens used this run")
        model = MODELS[tier]

        for attempt in (1, 2):
            start = time.time()
            try:
                reply = self._api.messages.parse(
                    # Thinking is on by default and its tokens count toward max_tokens;
                    # 4096 truncated the JSON of longer resumes. A cap, not a charge.
                    model=model, max_tokens=16000, system=system,
                    messages=[{"role": "user",
                               "content": f"<{input_kind}>\n{user_text}\n</{input_kind}>"}],
                    output_format=response_model,
                )
                if reply.parsed_output is None:
                    raise ValueError("no parsed output")
                self._log(agent_name, tier, model, reply.usage, start, ok=True)
                n = reply.usage.input_tokens + reply.usage.output_tokens
                with self._lock:
                    self.tokens_used += n
                    self.tokens_by_agent[agent_name] = self.tokens_by_agent.get(agent_name, 0) + n
                return reply.parsed_output
            except (ValidationError, ValueError):
                self._log(agent_name, tier, model, None, start, ok=False)
                if attempt == 2:
                    raise

    def _log(self, agent, tier, model, usage, start, ok):
        tin = usage.input_tokens if usage else 0
        tout = usage.output_tokens if usage else 0
        p_in, p_out = PRICES[tier]
        log.info("llm call", extra={  # fields, so CloudWatch can query them
            "agent": agent, "model": model, "ok": ok,
            "input_tokens": tin, "output_tokens": tout,
            "latency_s": round(time.time() - start, 2),
            "cost_usd": round(tin * p_in / 1e6 + tout * p_out / 1e6, 6),
        })

class FakeLLMClient:
    """Same call signature, no network. Tests give it canned objects per agent: one
    object, returned on every call, or a list, returned one per call in order."""
    def __init__(self, responses: dict[str, BaseModel | list[BaseModel]]):
        self.responses = responses
        self.calls: list[str] = []

    def call(self, agent_name, system, user_text, response_model,
             tier="fast", input_kind="input"):
        self.calls.append(agent_name)
        response = self.responses[agent_name]
        if isinstance(response, list):
            response = response.pop(0)
        return response.model_copy(deep=True)