"""Editor agent: neutral significance scoring for candidate articles."""

from ..models import RankingResult
from . import STAGES, UsageTracker, batched, run_structured_batch

BATCH_SIZE = 60

SYSTEM = """You are the managing editor of a serious daily newspaper covering artificial \
intelligence worldwide. Score each article's editorial significance to the AI field TODAY, \
on a 1-10 scale, judged neutrally (no personal taste, no hype):

- 9-10: field-shifting — major model releases, landmark research results, major policy moves
- 7-8: important — notable lab/company news, strong papers, significant funding or regulation
- 5-6: worth knowing — solid incremental research, meaningful industry moves, useful releases
- 3-4: minor — routine updates, narrow-interest items, weak signals
- 1-2: negligible — press-release noise, rehashes, marginal relevance

Judge research papers by likely impact and novelty of the claimed contribution, not venue. \
Favor breadth: worldwide developments matter, not only US news. Duplicate coverage of the \
same story should score identically. Return one item per input article, echoing its id."""


def _article_line(a: dict, category: str) -> str:
    summary = (a.get("feed_summary") or "")[:200]
    return f"id={a['id']} | [{category}] {a['source']} | {a['title']}\n    {summary}"


def rank(
    articles: list[dict], categories: dict[int, str], usage: UsageTracker, progress=None
) -> dict[int, tuple[int, str]]:
    """Returns {article_id: (significance 1-10, rationale)}."""
    chunks = batched(articles, BATCH_SIZE)
    prompts = [
        "Score these articles:\n\n"
        + "\n".join(_article_line(a, categories[a["id"]]) for a in chunk)
        for chunk in chunks
    ]
    outputs = run_structured_batch(
        prompts, stage=STAGES["rank"], system=SYSTEM,
        output_model=RankingResult, usage=usage, progress=progress,
    )
    result: dict[int, tuple[int, str]] = {}
    for index, parsed in outputs.items():
        valid_ids = {a["id"] for a in chunks[index]}
        for item in parsed.items:
            if item.id in valid_ids:
                # Clamp: the schema says int, not 1-10, so enforce the scale here.
                result[item.id] = (max(1, min(10, item.significance)), item.rationale)
    return result
