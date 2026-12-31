"""Pipeline orchestrator: collect → classify → rank → summarize → brief → store.

Run from the CLI:
    python -m app.pipeline                # build or rebuild today's edition
    python -m app.pipeline --if-missing   # do nothing if today's is complete
"""

import argparse
from contextlib import closing
from datetime import date
from typing import Callable, Optional

from . import collector, db
from .agents import UsageTracker
from .agents.briefing import write_briefing
from .agents.classifier import classify
from .agents.editor import rank
from .agents.summarizer import summarize

# Edition shape
TARGET_TOTAL = 55
MIN_SIGNIFICANCE = 4
CATEGORY_CAPS = {
    "research": 15,
    "labs": 12,
    "industry": 10,
    "policy": 8,
    "events": 8,
    "open_source": 10,
    "general": 10,
}
BRIEFING_STORY_COUNT = 12
LOOKBACK_HOURS = 36
CANDIDATE_WINDOW_HOURS = 48

ProgressFn = Callable[[str, str], None]


def _noop_progress(stage: str, detail: str) -> None:
    pass


def generate_edition(progress: Optional[ProgressFn] = None) -> str:
    """Build (or rebuild) today's edition. Returns the edition date (YYYY-MM-DD)."""
    report = progress or _noop_progress
    usage = UsageTracker()
    today = date.today().isoformat()

    # 1. Collect
    report("collecting", "fetching feeds")
    collector.collect_and_store(LOOKBACK_HOURS)

    db.init_db()
    with db.connect() as conn:
        edition = db.get_or_create_edition(conn, today)
        edition_id = edition["id"]
        db.set_edition_status(conn, edition_id, "generating")
        # Re-running the same day rebuilds the edition from scratch
        db.clear_edition_articles(conn, edition_id)
        candidate_ids = db.unassigned_recent_article_ids(
            conn, edition_id, CANDIDATE_WINDOW_HOURS
        )
        rows = db.get_articles_by_ids(conn, candidate_ids)
    candidates = [dict(r) for r in rows]

    if not candidates:
        with db.connect() as conn:
            db.set_edition_status(conn, edition_id, "empty")
        raise RuntimeError("No new articles collected — nothing to build an edition from.")

    try:
        # 2. Classify (relevance filter + category)
        report("classifying", f"{len(candidates)} articles")
        categories = classify(
            candidates, usage, progress=lambda d: report("classifying", d)
        )
        relevant = [a for a in candidates if a["id"] in categories]

        # 3. Rank
        report("ranking", f"{len(relevant)} relevant articles")
        scores = rank(relevant, categories, usage, progress=lambda d: report("ranking", d))

        # 4. Select: significance-desc with per-category caps and a floor
        ranked = sorted(
            (a for a in relevant if a["id"] in scores),
            key=lambda a: scores[a["id"]][0],
            reverse=True,
        )
        selected: list[dict] = []
        per_cat: dict[str, int] = {}
        for a in ranked:
            cat = categories[a["id"]]
            sig = scores[a["id"]][0]
            if sig < MIN_SIGNIFICANCE:
                break  # ranked is sorted desc — everything after is below the floor
            if per_cat.get(cat, 0) >= CATEGORY_CAPS.get(cat, 10):
                continue
            per_cat[cat] = per_cat.get(cat, 0) + 1
            selected.append(a)
            if len(selected) >= TARGET_TOTAL:
                break

        # 5. Summarize the selected articles
        report("summarizing", f"{len(selected)} selected articles")
        summaries = summarize(selected, usage, progress=lambda d: report("summarizing", d))
        selected = [a for a in selected if a["id"] in summaries]

        # 6. Store edition articles (rank = overall order by significance)
        with db.connect() as conn:
            for i, a in enumerate(selected, start=1):
                headline, summary = summaries[a["id"]]
                db.save_edition_article(
                    conn, edition_id, a["id"], categories[a["id"]], i,
                    scores[a["id"]][0], headline, summary,
                )

        # 7. Briefing from the top stories
        report("briefing", "writing the editor's note")
        top = [
            {
                "category": categories[a["id"]],
                "source": a["source"],
                "headline": summaries[a["id"]][0],
                "summary": summaries[a["id"]][1],
            }
            for a in selected[:BRIEFING_STORY_COUNT]
        ]
        briefing_text = (
            write_briefing(top, usage, progress=lambda d: report("briefing", d)) if top else ""
        )

        with db.connect() as conn:
            db.finalize_edition(conn, edition_id, briefing_text)
    except Exception:
        with db.connect() as conn:
            db.set_edition_status(conn, edition_id, "failed")
        raise

    report("done", usage.summary())
    print(f"Edition {today}: {len(selected)} articles. Usage: {usage.summary()}")
    return today


def _has_edition(day: str) -> bool:
    db.init_db()
    with closing(db.connect()) as conn:
        return db.get_edition_by_date(conn, day) is not None  # complete ones only


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Build today's edition")
    parser.add_argument(
        "--if-missing", action="store_true",
        help="do nothing if today's edition is complete (makes a repeat run free)",
    )
    args = parser.parse_args(argv)

    today = date.today().isoformat()
    if args.if_missing and _has_edition(today):
        print(f"Edition {today} already exists; nothing to do.")
        return

    def report(stage: str, detail: str) -> None:
        print(f"[{stage}] {detail}")

    generate_edition(progress=report)


if __name__ == "__main__":
    main()
