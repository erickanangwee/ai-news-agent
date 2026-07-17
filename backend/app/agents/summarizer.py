"""Summarizer agent: newspaper headline + 2-3 sentence summary per selected article."""

from ..models import SummaryBatch
from . import MODEL_FAST, UsageTracker, batched, get_client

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
    client = get_client()
    result: dict[int, tuple[str, str]] = {}
    batches = batched(articles, BATCH_SIZE)
    for i, batch in enumerate(batches):
        if progress:
            progress(f"batch {i + 1}/{len(batches)}")
        prompt = "Write headlines and summaries for these articles:\n\n" + "\n".join(
            _article_line(a) for a in batch
        )
        response = client.messages.parse(
            model=MODEL_FAST,
            max_tokens=8000,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_format=SummaryBatch,
        )
        usage.add(MODEL_FAST, response.usage)
        parsed = response.parsed_output
        if parsed is None:
            continue
        valid_ids = {a["id"] for a in batch}
        for item in parsed.items:
            if item.id in valid_ids:
                result[item.id] = (item.headline.strip(), item.summary.strip())
    return result
