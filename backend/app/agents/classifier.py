"""Triage agent: filters noise and assigns each article a category."""

from ..models import CATEGORY_LABELS, ClassificationBatch
from . import STAGES, UsageTracker, batched, run_structured_batch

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
    # Chunks of BATCH_SIZE articles per request (keeps each JSON reply small);
    # all chunks go out together as one Message Batch.
    chunks = batched(articles, BATCH_SIZE)
    prompts = [
        "Classify these articles:\n\n" + "\n".join(_article_line(a) for a in chunk)
        for chunk in chunks
    ]
    outputs = run_structured_batch(
        prompts, stage=STAGES["classify"], system=SYSTEM,
        output_model=ClassificationBatch, usage=usage, progress=progress,
    )
    result: dict[int, str] = {}
    for index, parsed in outputs.items():
        # Only trust ids we actually sent in that chunk - the model echoes them.
        valid_ids = {a["id"] for a in chunks[index]}
        for item in parsed.items:
            if item.id in valid_ids and item.is_ai_relevant:
                result[item.id] = item.category
    return result
