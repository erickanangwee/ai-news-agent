"""Shared plumbing for the agent pipeline: client, stage configs, batching, usage.

Every agent stage (classify, rank, summarize, brief) sends all of its requests
as ONE Message Batch: the requests within a stage are independent, the pipeline
is a background job where latency doesn't matter, and batches are billed at 50%
of standard prices. Stages still run one after another because each needs the
previous stage's output.
"""

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Callable, Optional, TypeVar

import anthropic
from anthropic.types.messages import MessageBatchIndividualResponse
from anthropic.types.messages.batch_create_params import Request
from dotenv import load_dotenv
from pydantic import BaseModel, TypeAdapter, ValidationError

load_dotenv()

log = logging.getLogger(__name__)

MODEL_FAST = "claude-haiku-5-5"   # classification + summaries (cheap, high volume)
MODEL_SMART = "claude-sonnet-5-5"  # editorial ranking + daily briefing

EFFORT_LEVELS = frozenset({"low", "medium", "high", "xhigh", "max"})


@dataclass(frozen=True)
class StageConfig:
    """How one pipeline stage calls Claude."""

    model: str
    # Both models think by default and thinking is billed as output tokens, so
    # effort is the main cost lever. "low" suits classification/short writing.
    effort: str
    # Must leave room for thinking *plus* the JSON answer. Only tokens actually
    # generated are billed, so a generous cap costs nothing extra.
    max_tokens: int

    def __post_init__(self) -> None:
        if self.effort not in EFFORT_LEVELS:
            raise ValueError(f"effort must be one of {sorted(EFFORT_LEVELS)}, got {self.effort!r}")
        if self.max_tokens <= 0:
            raise ValueError(f"max_tokens must be positive, got {self.max_tokens}")


# One row per stage: tune models/effort here, not inside the agents.
# Effort values are starting points from Anthropic's guidance ("low" for
# classification and content generation); ranking gets "medium" because it's
# the stage where editorial judgement matters most. Re-tune with
# scripts/compare_models.py if quality slips.
STAGES: dict[str, StageConfig] = {
    "classify": StageConfig(MODEL_FAST, "low", 16000),
    "rank": StageConfig(MODEL_SMART, "medium", 32000),
    "summarize": StageConfig(MODEL_FAST, "low", 16000),
    "brief": StageConfig(MODEL_SMART, "low", 16000),
}

# $/MTok (input, output) at standard list price. Haiku 5.5 moves to a higher
# rate card ($0.50/$2.50) for prompts over 100K tokens; ours are a few K, so the
# lower card is the one that applies.
PRICES: dict[str, tuple[float, float]] = {
    MODEL_FAST: (0.10, 0.50),
    MODEL_SMART: (2.00, 10.00),
}
BATCH_DISCOUNT = 0.5

# Most batches finish within minutes; the API's hard limit is 24h. An hour
# bounds how long an edition can hang before failing with a clear error.
BATCH_DEADLINE_S = 60 * 60
POLL_INTERVAL_S = 10

_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Copy backend/.env.example to backend/.env "
                "and add your key."
            )
        # Batch create/retrieve/results are still HTTP calls that can hit a
        # transient 429/5xx/529; 6 retries with backoff covers ~a minute of blips.
        _client = anthropic.Anthropic(max_retries=6)
    return _client


@dataclass
class UsageTracker:
    """Accumulates token usage and cost across all agent calls in one pipeline run."""

    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    by_model: dict = field(default_factory=dict)
    _cost_usd: float = 0.0

    def add(self, model: str, usage) -> None:
        self.calls += 1
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        m = self.by_model.setdefault(model, {"input": 0, "output": 0})
        m["input"] += usage.input_tokens
        m["output"] += usage.output_tokens
        # Price each call as the API reports it was served: batch results carry
        # service_tier="batch", so the discount follows reality, not our intent.
        # PRICES[model] KeyError = a model was changed without its price (a bug;
        # test_every_stage_model_has_a_price_and_valid_effort guards it).
        pin, pout = PRICES[model]
        multiplier = BATCH_DISCOUNT if usage.service_tier == "batch" else 1.0
        self._cost_usd += (usage.input_tokens * pin + usage.output_tokens * pout) / 1e6 * multiplier

    def estimated_cost_usd(self) -> float:
        return self._cost_usd

    def summary(self) -> str:
        return (
            f"{self.calls} API calls, {self.input_tokens:,} in / "
            f"{self.output_tokens:,} out tokens, ~${self.estimated_cost_usd():.3f}"
        )


def batched(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


# ── Message Batches ───────────────────────────────────────────────────────

T = TypeVar("T", bound=BaseModel)

_ID_PREFIX = "req-"


class BatchItemFailed(Exception):
    """One request in a batch produced no usable output (reason in the message)."""


def build_request(
    index: int, stage: StageConfig, system: str, prompt: str, output_model: type[BaseModel]
) -> Request:
    """One batch request asking for JSON that matches `output_model`.

    messages.parse() can't be used inside a batch, so this sends the same JSON
    schema parse() would (anthropic.transform_schema adapts a Pydantic schema
    to what structured outputs accepts) and parse_result() validates the reply.
    """
    if not prompt.strip():
        raise ValueError(f"prompt {index} is empty")
    schema = anthropic.transform_schema(TypeAdapter(output_model).json_schema())
    return Request(
        custom_id=f"{_ID_PREFIX}{index}",
        params={
            "model": stage.model,
            "max_tokens": stage.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {
                "effort": stage.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        },
    )


# Why a non-succeeded result produced nothing, keyed by result.type.
_UNSUCCESSFUL_REASON: dict[str, Callable] = {
    "errored": lambda r: f"errored: {r.error.error.type}: {r.error.error.message}",
    "canceled": lambda r: "canceled",
    "expired": lambda r: "expired (not processed within 24h)",
}

# Stop reasons that mean the text (if any) is not a complete answer.
_BAD_STOP_REASON: dict[str, Callable] = {
    "refusal": lambda m: "refused"
    + (f" ({m.stop_details.category})" if m.stop_details and m.stop_details.category else ""),
    "max_tokens": lambda m: "hit max_tokens before finishing the answer",
}


def parse_result(item: MessageBatchIndividualResponse, output_model: type[T]) -> T:
    """Validated output for one batch result, or BatchItemFailed saying why not."""
    result = item.result
    if result.type != "succeeded":
        raise BatchItemFailed(_UNSUCCESSFUL_REASON[result.type](result))

    message = result.message
    if message.stop_reason in _BAD_STOP_REASON:
        raise BatchItemFailed(_BAD_STOP_REASON[message.stop_reason](message))

    # Read by block type: the response may open with thinking blocks.
    texts = [b.text for b in message.content if b.type == "text"]
    if not texts:
        raise BatchItemFailed("no text block in the response")
    try:
        return output_model.model_validate_json("".join(texts))
    except ValidationError as e:
        raise BatchItemFailed(f"invalid output: {e.error_count()} validation error(s)") from e


def _wait_for_batch(client: anthropic.Anthropic, batch_id: str, progress) -> None:
    """Poll until the batch ends; cancel it and raise if it outlives the deadline."""
    deadline = time.monotonic() + BATCH_DEADLINE_S
    while True:
        batch = client.messages.batches.retrieve(batch_id)
        if batch.processing_status == "ended":
            return
        if time.monotonic() >= deadline:
            client.messages.batches.cancel(batch_id)
            raise TimeoutError(
                f"Batch {batch_id} still running after {BATCH_DEADLINE_S // 60} min; "
                "canceled it. Anthropic's batch queue is slow right now - try again later."
            )
        counts = batch.request_counts
        done = counts.succeeded + counts.errored + counts.canceled + counts.expired
        if progress:
            progress(f"batch queued at Anthropic: {done}/{done + counts.processing} done")
        time.sleep(POLL_INTERVAL_S)


def run_structured_batch(
    prompts: list[str],
    *,
    stage: StageConfig,
    system: str,
    output_model: type[T],
    usage: UsageTracker,
    progress: Optional[Callable[[str], None]] = None,
) -> dict[int, T]:
    """Run every prompt as one Message Batch; returns {prompt index: parsed output}.

    A failed request is logged and left out (one bad batch shouldn't sink the
    whole edition), but if *every* request fails this raises: an empty stage
    would otherwise quietly produce an empty newspaper.
    """
    if not isinstance(prompts, list) or not all(isinstance(p, str) for p in prompts):
        raise TypeError("prompts must be a list of strings")
    if not prompts:
        return {}

    client = get_client()
    requests = [build_request(i, stage, system, p, output_model) for i, p in enumerate(prompts)]
    batch = client.messages.batches.create(requests=requests)
    log.info("submitted batch %s (%d requests, %s)", batch.id, len(requests), stage.model)
    _wait_for_batch(client, batch.id, progress)

    parsed: dict[int, T] = {}
    failures: list[str] = []
    # Results arrive in any order - key by custom_id, never by position.
    for item in client.messages.batches.results(batch.id):
        index = int(item.custom_id.removeprefix(_ID_PREFIX))
        if item.result.type == "succeeded":
            # Billed even if the output turns out unusable.
            usage.add(stage.model, item.result.message.usage)
        try:
            parsed[index] = parse_result(item, output_model)
        except BatchItemFailed as e:
            failures.append(f"{item.custom_id}: {e}")
            log.warning("batch %s request %s skipped: %s", batch.id, item.custom_id, e)

    if not parsed:
        raise RuntimeError(f"All {len(prompts)} requests in batch {batch.id} failed: {failures}")
    assert set(parsed) <= set(range(len(prompts))), "result index outside the submitted range"
    return parsed
