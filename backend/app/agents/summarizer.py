"""Summarizer agent: newspaper headline + 2-3 sentence summary per selected article."""

from ..models import SummaryBatch
from . import STAGES, UsageTracker, batched, run_structured_batch

BATCH_SIZE = 15

SYSTEM = """You are a copy editor at a serious daily newspaper covering artificial intelligence.

For each article, write:
- headline: a clear, informative newspaper headline (max ~12 words, no clickbait, no colons-
  everywhere academic style; for papers, say what the result is in plain language)
- summary: 2-3 sentences. First: what happened, concretely. Then: why it matters to someone
  following the AI field. Plain, precise prose — no marketing language, no "delve", no hype.

Work only from the given title and excerpt; never invent specifics that aren't there.
Return one item per input article, echoing its id exactly."""


def _article_line(a: dict) -> str:
    summary = (a.get("feed_summary") or "")[:500]
    return f"id={a['id']} | {a['source']} | {a['title']}\n    {summary}"


def summarize(articles: list[dict], usage: UsageTracker, progress=None) -> dict[int, tuple[str, str]]:
    """Returns {article_id: (headline, summary)}."""
    chunks = batched(articles, BATCH_SIZE)
    prompts = [
        "Write headlines and summaries for these articles:\n\n"
        + "\n".join(_article_line(a) for a in chunk)
        for chunk in chunks
    ]
    outputs = run_structured_batch(
        prompts, stage=STAGES["summarize"], system=SYSTEM,
        output_model=SummaryBatch, usage=usage, progress=progress,
    )
    result: dict[int, tuple[str, str]] = {}
    for index, parsed in outputs.items():
        valid_ids = {a["id"] for a in chunks[index]}
        for item in parsed.items:
            if item.id in valid_ids:
                result[item.id] = (item.headline.strip(), item.summary.strip())
    return result
