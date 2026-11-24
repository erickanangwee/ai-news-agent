"""Unit tests for the batch plumbing in app/agents/__init__.py.

Why unit tests (not integration): every real call to the Batches API costs money
and can take minutes, so these tests exercise the pure pieces - building a
request, interpreting each kind of batch result, and the cost maths - using the
SDK's *real* response types (validated from the same JSON shape the API
returns), not hand-rolled fakes. The end-to-end path against the live API is
covered separately by scripts/compare_models.py, which is opt-in and billed.
"""

import re

import pytest
from anthropic.types import Usage
from anthropic.types.messages import MessageBatchIndividualResponse
from pydantic import BaseModel

from app.agents import (
    EFFORT_LEVELS,
    PRICES,
    STAGES,
    BatchItemFailed,
    StageConfig,
    UsageTracker,
    build_request,
    parse_result,
)


class Item(BaseModel):
    id: int
    label: str


class Out(BaseModel):
    items: list[Item]


STAGE = StageConfig(model="claude-haiku-5-5", effort="low", max_tokens=16000)


# ── helpers that build API-shaped results ─────────────────────────────────


def _message(content: list[dict], stop_reason: str = "end_turn", **extra) -> dict:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "service_tier": "batch"},
        **extra,
    }


def _succeeded(content: list[dict], stop_reason: str = "end_turn", **extra):
    return MessageBatchIndividualResponse.model_validate(
        {
            "custom_id": "req-0",
            "result": {"type": "succeeded", "message": _message(content, stop_reason, **extra)},
        }
    )


THINKING = {"type": "thinking", "thinking": "", "signature": "sig"}
GOOD_JSON = '{"items": [{"id": 1, "label": "research"}]}'


# ── build_request ─────────────────────────────────────────────────────────


def test_build_request_carries_schema_effort_and_model():
    req = build_request(0, STAGE, "SYSTEM", "PROMPT", Out)
    params = req["params"]

    assert re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", req["custom_id"])  # API's id rule
    assert params["model"] == "claude-haiku-5-5"
    assert params["max_tokens"] == 16000
    assert params["system"] == "SYSTEM"
    # Must end on a user turn: the new models reject assistant prefill.
    assert params["messages"] == [{"role": "user", "content": "PROMPT"}]
    assert params["output_config"]["effort"] == "low"
    fmt = params["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert "items" in fmt["schema"]["properties"]
    # Sampling params 400 on Haiku 5.5 - make sure none sneak in.
    assert not {"temperature", "top_p", "top_k"} & params.keys()


def test_build_request_ids_are_unique_per_index():
    ids = {build_request(i, STAGE, "S", "P", Out)["custom_id"] for i in range(3)}
    assert len(ids) == 3


def test_build_request_rejects_empty_prompt():
    with pytest.raises(ValueError):
        build_request(0, STAGE, "SYSTEM", "   ", Out)


def test_stage_config_rejects_unknown_effort():
    with pytest.raises(ValueError):
        StageConfig(model="claude-haiku-5-5", effort="extreme", max_tokens=100)


# ── parse_result: the happy path ──────────────────────────────────────────


def test_parse_result_skips_leading_thinking_block():
    # New models think by default, so content[0] may be a thinking block,
    # not the answer. Reading by position would break here.
    result = _succeeded([THINKING, {"type": "text", "text": GOOD_JSON}])
    parsed = parse_result(result, Out)
    assert parsed == Out(items=[Item(id=1, label="research")])


# ── parse_result: every failure mode raises, none returns a silent None ───


@pytest.mark.parametrize(
    "result, reason",
    [
        (_succeeded([{"type": "text", "text": "not json"}]), "invalid output"),
        (_succeeded([{"type": "text", "text": '{"items": [{"id": "x"}]}'}]), "invalid output"),
        (_succeeded([THINKING]), "no text"),
        (_succeeded([THINKING], stop_reason="max_tokens"), "max_tokens"),
        (_succeeded([{"type": "text", "text": ""}], stop_reason="refusal"), "refused"),
        (
            MessageBatchIndividualResponse.model_validate(
                {
                    "custom_id": "req-0",
                    "result": {
                        "type": "errored",
                        "error": {
                            "type": "error",
                            "error": {"type": "overloaded_error", "message": "busy"},
                        },
                    },
                }
            ),
            "overloaded_error",
        ),
        (
            MessageBatchIndividualResponse.model_validate(
                {"custom_id": "req-0", "result": {"type": "expired"}}
            ),
            "expired",
        ),
        (
            MessageBatchIndividualResponse.model_validate(
                {"custom_id": "req-0", "result": {"type": "canceled"}}
            ),
            "canceled",
        ),
    ],
    ids=["bad-json", "schema-mismatch", "no-text", "max-tokens", "refusal",
         "errored", "expired", "canceled"],
)
def test_parse_result_failures_raise_with_reason(result, reason):
    with pytest.raises(BatchItemFailed, match=reason):
        parse_result(result, Out)


# ── UsageTracker cost maths ───────────────────────────────────────────────


def test_batch_usage_is_billed_at_half_price():
    tracker = UsageTracker()
    tracker.add(
        "claude-haiku-5-5",
        Usage(input_tokens=1_000_000, output_tokens=1_000_000, service_tier="batch"),
    )
    # Haiku 5.5: $0.10 in + $0.50 out per MTok, halved for batch.
    assert tracker.estimated_cost_usd() == pytest.approx(0.30)


def test_standard_usage_is_billed_at_list_price():
    tracker = UsageTracker()
    tracker.add(
        "claude-sonnet-5-5",
        Usage(input_tokens=1_000_000, output_tokens=1_000_000, service_tier="standard"),
    )
    # Sonnet 5.5: $2 in + $10 out per MTok.
    assert tracker.estimated_cost_usd() == pytest.approx(12.0)


def test_every_stage_model_has_a_price_and_valid_effort():
    # Guards against changing a model id in STAGES without updating PRICES,
    # which would otherwise surface only mid-run, after money was spent.
    for name, stage in STAGES.items():
        assert stage.model in PRICES, name
        assert stage.effort in EFFORT_LEVELS, name
