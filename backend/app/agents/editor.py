"""Editor agent: neutral significance scoring for candidate articles."""

from ..models import RankingResult
from . import MODEL_SMART, UsageTracker, batched, get_client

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
    client = get_client()
    result: dict[int, tuple[int, str]] = {}
    batches = batched(articles, BATCH_SIZE)
    for i, batch in enumerate(batches):
        if progress:
            progress(f"batch {i + 1}/{len(batches)}")
        prompt = "Score these articles:\n\n" + "\n".join(
            _article_line(a, categories[a["id"]]) for a in batch
        )
        response = client.messages.parse(
            model=MODEL_SMART,
            max_tokens=16000,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_format=RankingResult,
        )
        usage.add(MODEL_SMART, response.usage)
        parsed = response.parsed_output
        if parsed is None:
            continue
        valid_ids = {a["id"] for a in batch}
        for item in parsed.items:
            if item.id in valid_ids:
                result[item.id] = (max(1, min(10, item.significance)), item.rationale)
    return result
