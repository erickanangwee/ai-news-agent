"""Shared plumbing for the agent pipeline: client, model ids, usage tracking."""

import os
from dataclasses import dataclass, field

import anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL_FAST = "claude-haiku-4-5"   # classification + summaries (cheap, batched)
MODEL_SMART = "claude-sonnet-5"   # editorial ranking + daily briefing

_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Copy backend/.env.example to backend/.env "
                "and add your key."
            )
        # A pipeline run makes dozens of calls, so a transient 529/429 on any one
        # of them fails the whole edition. The SDK retries 429/5xx/529 with
        # exponential backoff; 6 retries stretches that window to roughly a
        # minute, which covers most capacity blips. Latency doesn't matter here —
        # this is a batch job, not a request/response path.
        _client = anthropic.Anthropic(max_retries=6)
    return _client


@dataclass
class UsageTracker:
    """Accumulates token usage across all agent calls in one pipeline run."""

    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    by_model: dict = field(default_factory=dict)

    def add(self, model: str, usage) -> None:
        self.calls += 1
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        m = self.by_model.setdefault(model, {"input": 0, "output": 0})
        m["input"] += usage.input_tokens
        m["output"] += usage.output_tokens

    def estimated_cost_usd(self) -> float:
        # $/MTok: haiku 1/5, sonnet 3/15 (sticker prices)
        prices = {MODEL_FAST: (1.0, 5.0), MODEL_SMART: (3.0, 15.0)}
        total = 0.0
        for model, u in self.by_model.items():
            pin, pout = prices.get(model, (5.0, 25.0))
            total += u["input"] / 1e6 * pin + u["output"] / 1e6 * pout
        return total

    def summary(self) -> str:
        return (
            f"{self.calls} API calls, {self.input_tokens:,} in / "
            f"{self.output_tokens:,} out tokens, ~${self.estimated_cost_usd():.3f}"
        )


def batched(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]
