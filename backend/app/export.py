"""Turn news.db into the static JSON files the hosted site reads.

What: writes index.json, editions/<date>.json and search.json.
Why:  GitHub Pages only serves files; it cannot run FastAPI or SQLite.
Where: publish.yml runs it after app.state and before `vite build`, which copies
       frontend/public/ into the site. It only reads the DB.

    python -m app.export [--db news.db] [--out ../frontend/public/data]
"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import TypeAdapter

from . import db
from .collector import is_web_url
from .models import (
    CATEGORY_LABELS,
    CATEGORY_ORDER,
    ArticleOut,
    EditionOut,
    EditionSummaryOut,
    SearchResultOut,
    SectionOut,
)

DEFAULT_OUT = Path(__file__).resolve().parent.parent.parent / "frontend" / "public" / "data"


# ── Rows to models (api.py uses these too, until it is deleted) ───────────


def row_to_article(row: sqlite3.Row) -> ArticleOut:
    return ArticleOut(
        id=row["article_id"],
        url=row["url"],
        source=row["source"],
        region=row["region"],
        published_at=row["published_at"],
        headline=row["headline"],
        summary=row["summary"],
        category=row["category"],
        category_label=CATEGORY_LABELS.get(row["category"], row["category"]),
        rank=row["rank"],
        significance=row["significance"],
        read=bool(row["read_at"]),
        bookmarked=bool(row["bookmarked_at"]),
    )


def edition_summary(row: sqlite3.Row) -> EditionSummaryOut:
    return EditionSummaryOut(
        id=row["id"], date=row["date"], number=row["number"], article_count=row["article_count"]
    )


def edition_out(edition: sqlite3.Row, articles: list[ArticleOut]) -> EditionOut:
    by_cat: dict[str, list[ArticleOut]] = {}
    for article in articles:
        by_cat.setdefault(article.category, []).append(article)
    sections = [
        SectionOut(category=cat, label=CATEGORY_LABELS[cat], articles=by_cat[cat])
        for cat in CATEGORY_ORDER
        if cat in by_cat
    ]
    return EditionOut(
        id=edition["id"],
        date=edition["date"],
        number=edition["number"],
        briefing=edition["briefing"],
        article_count=edition["article_count"],
        sections=sections,
    )


# ── Export ────────────────────────────────────────────────────────────────


def _public_article(row: sqlite3.Row) -> ArticleOut:
    article = row_to_article(row)
    # The collector already drops these. Checked again because this is the last
    # stop before the page, and older rows predate the collector's check.
    if not is_web_url(article.url):
        raise ValueError(f"article {article.id} has an unsafe link: {article.url!r}")
    # Never publish reading history, even from a DB that was not pruned.
    return article.model_copy(update={"read": False, "bookmarked": False})


def export(db_path: Path, out_dir: Path) -> int:
    """Write every complete edition as JSON. Returns how many there were."""
    with closing(db.connect_existing(db_path)) as conn:
        editions = db.list_editions(conn)  # newest first
        stories = {
            e["date"]: [_public_article(r) for r in db.get_edition_articles(conn, e["id"])]
            for e in editions
        }

    files = {
        "index.json": [edition_summary(e) for e in editions],
        "search.json": [
            # The browser builds its own snippet around the words searched for.
            SearchResultOut(article=a, edition_date=day, snippet="")
            for day, articles in stories.items()
            for a in articles
        ],
        **{f"editions/{e['date']}.json": edition_out(e, stories[e["date"]]) for e in editions},
    }
    # Everything above is in memory, so a bad row stops us before any file exists.
    for name, content in files.items():
        target = out_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(TypeAdapter(type(content)).dump_json(content))
    return len(editions)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export news.db as static JSON")
    parser.add_argument("--db", type=Path, default=db.DB_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    print(f"Exported {export(args.db, args.out)} editions to {args.out}")


if __name__ == "__main__":
    main()
