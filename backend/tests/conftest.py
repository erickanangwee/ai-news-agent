"""Shared fixtures: a real, temporary SQLite file per test.

Real files rather than mocks or `:memory:`, because the risk in this code is in
the SQL and in file-level behaviour (VACUUM, corruption, a missing path).
"""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import db
from app.collector import url_hash


def days_ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


class NewsDb:
    """Fills one database through the app's own db functions, so tests can't
    drift from the real schema."""

    def __init__(self, path: Path):
        self.path = path

    def query(self, sql: str, *args) -> list[tuple]:
        # closing(): sqlite3's own `with` commits but does not close, and Windows
        # cannot overwrite or delete a file that is still open.
        with closing(db.connect(self.path)) as conn, conn:
            return [tuple(r) for r in conn.execute(sql, args)]

    def add_article(self, slug: str, *, collected: float = 0, published: float | None = 0,
                    url: str | None = None) -> int:
        """`collected`/`published` are ages in days; published=None means undated."""
        url = url or f"https://example.com/{slug}"
        with closing(db.connect(self.path)) as conn, conn:
            [article_id] = db.insert_articles(conn, [{
                "url": url, "url_hash": url_hash(url), "title": f"Title {slug}",
                "source": "Example", "region": "Global", "category_hint": None,
                "feed_summary": f"excerpt {slug}",
                "published_at": None if published is None else days_ago(published),
            }])
            conn.execute("UPDATE articles SET collected_at = ? WHERE id = ?",
                         (days_ago(collected), article_id))
        return article_id

    def add_edition(self, date: str, article_ids: list[int], *, status: str = "complete",
                    created: float = 0) -> int:
        """`created` is the edition's age in days."""
        categories = ["research", "labs"]
        with closing(db.connect(self.path)) as conn, conn:
            edition_id = db.get_or_create_edition(conn, date)["id"]
            for rank, article_id in enumerate(article_ids, start=1):
                db.save_edition_article(
                    conn, edition_id, article_id, categories[rank % 2], rank, 8,
                    f"Headline {article_id}", f"Summary {article_id}",
                )
            db.finalize_edition(conn, edition_id, f"Briefing {date}")
            db.set_edition_status(conn, edition_id, status)
            conn.execute("UPDATE editions SET created_at = ? WHERE id = ?",
                         (days_ago(created), edition_id))
        return edition_id

    def mark_read_and_bookmarked(self, article_id: int) -> None:
        with closing(db.connect(self.path)) as conn, conn:
            db.mark_read(conn, article_id)
            db.toggle_bookmark(conn, article_id)


@pytest.fixture
def news_db(tmp_path, monkeypatch) -> NewsDb:
    path = tmp_path / "news.db"
    # Also the app-wide default, so no test can touch the real news.db.
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init_db()
    return NewsDb(path)
