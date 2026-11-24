"""Compare the old classifier (Haiku 4.5, direct calls) with the new one (Haiku 5.5, batch).

What it does:
    Takes the N most recent articles from news.db and classifies them twice:
    once exactly the way the old code did (claude-haiku-4-5 via messages.parse,
    one direct call per chunk), and once through the real new code path
    (app.agents.classifier.classify -> claude-haiku-5-5 in a Message Batch).
    Prints how often the two agree on relevance and category, the
    disagreements, and what each run cost.

Why it exists:
    The model/batch migration was a cost change, so it must not quietly change
    *which* stories make the paper. Classification is the highest-volume stage
    and has a categorical output, so it's the one stage whose quality can be
    measured by agreement rather than by eye. It also exercises the full live
    batch path (submit -> poll -> results -> parse) that the free unit tests
    can't reach.

Where it fits:
    Run by hand after changing a model or effort level in STAGES:
        cd backend && uv run python scripts/compare_models.py --n 50
    Depends on backend/.env (ANTHROPIC_API_KEY) and an existing news.db.
    It is BILLED (a few cents at --n 50, mostly the old model) and writes
    nothing to the database.
"""

import argparse
import sys
from pathlib import Path

# Run as a plain script from backend/: make `app` importable like `-m app.pipeline` does.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db  # noqa: E402
from app.agents import UsageTracker, batched, get_client  # noqa: E402
from app.agents.classifier import BATCH_SIZE, SYSTEM, _article_line, classify  # noqa: E402
from app.models import ClassificationBatch  # noqa: E402

OLD_MODEL = "claude-haiku-4-5"
OLD_PRICE = (1.00, 5.00)  # $/MTok in/out, standard (old code didn't batch)


def classify_old(articles: list[dict]) -> tuple[dict[int, str], float]:
    """The pre-migration classifier, reproduced verbatim. Returns (result, cost $)."""
    client = get_client()
    result: dict[int, str] = {}
    cost = 0.0
    for chunk in batched(articles, BATCH_SIZE):
        prompt = "Classify these articles:\n\n" + "\n".join(_article_line(a) for a in chunk)
        response = client.messages.parse(
            model=OLD_MODEL, max_tokens=8000, system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_format=ClassificationBatch,
        )
        u = response.usage
        cost += (u.input_tokens * OLD_PRICE[0] + u.output_tokens * OLD_PRICE[1]) / 1e6
        if response.parsed_output is None:
            print(f"  old: chunk of {len(chunk)} returned no parsed output", file=sys.stderr)
            continue
        valid = {a["id"] for a in chunk}
        result.update(
            {i.id: i.category for i in response.parsed_output.items
             if i.id in valid and i.is_ai_relevant}
        )
    return result, cost


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n", type=int, default=50, help="number of recent articles (1-500)")
    args = parser.parse_args()
    if not 1 <= args.n <= 500:
        raise SystemExit("--n must be between 1 and 500")

    with db.connect() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM articles ORDER BY id DESC LIMIT ?", (args.n,))]
        articles = [dict(r) for r in db.get_articles_by_ids(conn, ids)]
    if not articles:
        raise SystemExit("news.db has no articles - run the collector first")

    print(f"Classifying {len(articles)} articles with {OLD_MODEL} (direct)...")
    old, old_cost = classify_old(articles)
    print("Classifying with the new batch path (may take a few minutes)...")
    usage = UsageTracker()
    new = classify(articles, usage, progress=lambda d: print(f"  {d}"))

    # Agreement: relevance is in/out of the dict; category only where both say relevant.
    same_relevance = sum((a["id"] in old) == (a["id"] in new) for a in articles)
    both = [a for a in articles if a["id"] in old and a["id"] in new]
    same_category = sum(old[a["id"]] == new[a["id"]] for a in both)
    disagreements = [
        (a["title"][:70], old.get(a["id"], "-"), new.get(a["id"], "-"))
        for a in articles if old.get(a["id"]) != new.get(a["id"])
    ]

    n = len(articles)
    print(f"\nRelevance agreement: {same_relevance}/{n} ({same_relevance / n:.0%})")
    if both:
        print(f"Category agreement (both relevant): {same_category}/{len(both)} "
              f"({same_category / len(both):.0%})")
    print(f"Relevant: old {len(old)}, new {len(new)}")
    print(f"\nCost  old: ${old_cost:.4f}   new: ${usage.estimated_cost_usd():.4f}  ({usage.summary()})")
    if disagreements:
        print("\nDisagreements (title | old | new), first 20:")
        for title, o, nw in disagreements[:20]:
            print(f"  {title:<70} | {o:<11} | {nw}")


if __name__ == "__main__":
    main()
