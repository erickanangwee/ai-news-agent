"""Triage agent: filters noise and assigns each article a category."""

from ..models import CATEGORY_LABELS, ClassificationBatch
from . import MODEL_FAST, UsageTracker, batched, get_client

BATCH_SIZE = 25

SYSTEM = f"""You are the triage editor of a serious daily newspaper covering artificial intelligence worldwide.

For each article you receive, decide:
1. is_ai_relevant — true only if the article is substantively about AI/ML: research, models, \
tools, companies, policy, or their direct impact. Generic tech news, crypto, gadgets, and \
tangential mentions are NOT relevant.
2. category — exactly one of:
{chr(10).join(f"   - {key}: {label}" for key, label in CATEGORY_LABELS.items())}

Guidance:
- research: papers (all arXiv items belong here) and technical research write-ups
- labs: announcements *from or about* AI labs and model providers (new models, products, org news)
- industry: funding, chips/infrastructure, enterprise adoption, market moves
- policy: regulation, governance, safety debates, geopolitics, societal impact
- events: conferences, workshops, seminars, competitions
- open_source: open model/tool/dataset/framework releases and ecosystem news
- general: relevant AI journalism that fits nowhere else

Return one item per input article, echoing its id exactly."""


def _article_line(a: dict) -> str:
    hint = f" [feed hint: {a['category_hint']}]" if a.get("category_hint") else ""
    summary = (a.get("feed_summary") or "")[:250]
    return f"id={a['id']} | {a['source']}{hint} | {a['title']}\n    {summary}"


def classify(articles: list[dict], usage: UsageTracker, progress=None) -> dict[int, str]:
    """Returns {article_id: category} for relevant articles only."""
    client = get_client()
    result: dict[int, str] = {}
    batches = batched(articles, BATCH_SIZE)
    for i, batch in enumerate(batches):
        if progress:
            progress(f"batch {i + 1}/{len(batches)}")
        prompt = "Classify these articles:\n\n" + "\n".join(_article_line(a) for a in batch)
        response = client.messages.parse(
            model=MODEL_FAST,
            max_tokens=8000,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_format=ClassificationBatch,
        )
        usage.add(MODEL_FAST, response.usage)
        parsed = response.parsed_output
        if parsed is None:
            continue  # skip a malformed batch rather than failing the run
        valid_ids = {a["id"] for a in batch}
        for item in parsed.items:
            if item.id in valid_ids and item.is_ai_relevant:
                result[item.id] = item.category
    return result
