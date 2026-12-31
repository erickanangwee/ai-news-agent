"""SQLite storage: articles, editions, reading state, and FTS5 search."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "news.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id            INTEGER PRIMARY KEY,
    url           TEXT NOT NULL,
    url_hash      TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL,
    source        TEXT NOT NULL,
    region        TEXT,
    category_hint TEXT,
    feed_summary  TEXT,
    published_at  TEXT,
    collected_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS editions (
    id            INTEGER PRIMARY KEY,
    date          TEXT NOT NULL UNIQUE,
    number        INTEGER NOT NULL,
    briefing      TEXT,
    status        TEXT NOT NULL DEFAULT 'generating',
    article_count INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS edition_articles (
    edition_id   INTEGER NOT NULL REFERENCES editions(id) ON DELETE CASCADE,
    article_id   INTEGER NOT NULL REFERENCES articles(id),
    category     TEXT NOT NULL,
    rank         INTEGER NOT NULL,
    significance INTEGER NOT NULL,
    headline     TEXT NOT NULL,
    summary      TEXT NOT NULL,
    PRIMARY KEY (edition_id, article_id)
);

CREATE TABLE IF NOT EXISTS article_state (
    article_id    INTEGER PRIMARY KEY REFERENCES articles(id),
    read_at       TEXT,
    bookmarked_at TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
    headline, summary, title, source,
    article_id UNINDEXED, edition_id UNINDEXED
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    """Open `path`, or the app's own DB_PATH (creating the file if needed)."""
    # Resolved here, not as a default argument, so tests can repoint DB_PATH.
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def connect_existing(path: Path) -> sqlite3.Connection:
    """Like connect(), but a missing file is an error. sqlite3 would otherwise
    create an empty DB, so a mistyped path would look like "no editions"."""
    if not path.is_file():
        raise FileNotFoundError(f"no database at {path}")
    return connect(path)


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


# ── Articles ──────────────────────────────────────────────────────────────


def insert_articles(conn: sqlite3.Connection, articles: list[dict[str, Any]]) -> list[int]:
    """Insert articles, skipping ones whose url_hash already exists.

    Returns the ids of the newly inserted rows.
    """
    new_ids: list[int] = []
    for a in articles:
        cur = conn.execute(
            """INSERT OR IGNORE INTO articles
               (url, url_hash, title, source, region, category_hint, feed_summary,
                published_at, collected_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                a["url"], a["url_hash"], a["title"], a["source"], a.get("region"),
                a.get("category_hint"), a.get("feed_summary"), a.get("published_at"),
                now_iso(),
            ),
        )
        if cur.rowcount:
            new_ids.append(cur.lastrowid)
    return new_ids


def known_url_hashes(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT url_hash FROM articles")}


def recent_titles(conn: sqlite3.Connection, days: int = 7) -> set[str]:
    rows = conn.execute(
        "SELECT title FROM articles WHERE collected_at >= datetime('now', ?)",
        (f"-{days} days",),
    )
    return {r[0].strip().lower() for r in rows}


def get_articles_by_ids(conn: sqlite3.Connection, ids: list[int]) -> list[sqlite3.Row]:
    if not ids:
        return []
    q = ",".join("?" * len(ids))
    return list(conn.execute(f"SELECT * FROM articles WHERE id IN ({q})", ids))


def unassigned_recent_article_ids(
    conn: sqlite3.Connection, edition_id: int, hours: int
) -> list[int]:
    """Unprinted articles collected since the last complete edition before this
    one, and within `hours`. Older ones were already judged, and paid for, then.
    """
    # Built in Python to match the format now_iso() stores. SQLite's datetime()
    # puts a space where these have a "T", so it lets the whole cutoff date in.
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")
    # An edition's row is created just after its articles are collected, so
    # created_at separates judged from new. `>` because both can share a second.
    # Skipping this edition's own row lets a same-day rebuild see its articles.
    rows = conn.execute(
        """SELECT a.id FROM articles a
           WHERE a.collected_at >= :cutoff
             AND a.collected_at > COALESCE(
                 (SELECT MAX(created_at) FROM editions
                  WHERE status = 'complete' AND id != :edition_id), '')
             AND NOT EXISTS (SELECT 1 FROM edition_articles ea WHERE ea.article_id = a.id)
           ORDER BY a.published_at DESC""",
        {"cutoff": cutoff, "edition_id": edition_id},
    )
    return [r[0] for r in rows]


# ── Editions ──────────────────────────────────────────────────────────────


def get_or_create_edition(conn: sqlite3.Connection, date: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM editions WHERE date = ?", (date,)).fetchone()
    if row:
        return row
    number = conn.execute("SELECT COUNT(*) + 1 FROM editions").fetchone()[0]
    conn.execute(
        "INSERT INTO editions (date, number, status, created_at) VALUES (?, ?, 'generating', ?)",
        (date, number, now_iso()),
    )
    return conn.execute("SELECT * FROM editions WHERE date = ?", (date,)).fetchone()


def clear_edition_articles(conn: sqlite3.Connection, edition_id: int) -> None:
    conn.execute("DELETE FROM search_index WHERE edition_id = ?", (edition_id,))
    conn.execute("DELETE FROM edition_articles WHERE edition_id = ?", (edition_id,))


def save_edition_article(
    conn: sqlite3.Connection,
    edition_id: int,
    article_id: int,
    category: str,
    rank: int,
    significance: int,
    headline: str,
    summary: str,
) -> None:
    conn.execute(
        """INSERT OR REPLACE INTO edition_articles
           (edition_id, article_id, category, rank, significance, headline, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (edition_id, article_id, category, rank, significance, headline, summary),
    )
    art = conn.execute("SELECT title, source FROM articles WHERE id = ?", (article_id,)).fetchone()
    conn.execute(
        """INSERT INTO search_index (headline, summary, title, source, article_id, edition_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (headline, summary, art["title"], art["source"], article_id, edition_id),
    )


def finalize_edition(conn: sqlite3.Connection, edition_id: int, briefing: str) -> None:
    count = conn.execute(
        "SELECT COUNT(*) FROM edition_articles WHERE edition_id = ?", (edition_id,)
    ).fetchone()[0]
    conn.execute(
        "UPDATE editions SET briefing = ?, status = 'complete', article_count = ? WHERE id = ?",
        (briefing, count, edition_id),
    )


def set_edition_status(conn: sqlite3.Connection, edition_id: int, status: str) -> None:
    conn.execute("UPDATE editions SET status = ? WHERE id = ?", (status, edition_id))


def list_editions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM editions WHERE status = 'complete' ORDER BY date DESC"
        )
    )


def get_edition_by_date(conn: sqlite3.Connection, date: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM editions WHERE date = ? AND status = 'complete'", (date,)
    ).fetchone()


def get_latest_edition(conn: sqlite3.Connection) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM editions WHERE status = 'complete' ORDER BY date DESC LIMIT 1"
    ).fetchone()


def get_edition_articles(conn: sqlite3.Connection, edition_id: int) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """SELECT ea.*, a.url, a.source, a.region, a.published_at,
                      s.read_at, s.bookmarked_at
               FROM edition_articles ea
               JOIN articles a ON a.id = ea.article_id
               LEFT JOIN article_state s ON s.article_id = ea.article_id
               WHERE ea.edition_id = ?
               ORDER BY ea.rank ASC""",
            (edition_id,),
        )
    )


# ── Reading state ─────────────────────────────────────────────────────────


def mark_read(conn: sqlite3.Connection, article_id: int) -> None:
    conn.execute(
        """INSERT INTO article_state (article_id, read_at) VALUES (?, ?)
           ON CONFLICT(article_id) DO UPDATE SET read_at = excluded.read_at""",
        (article_id, now_iso()),
    )


def toggle_bookmark(conn: sqlite3.Connection, article_id: int) -> bool:
    row = conn.execute(
        "SELECT bookmarked_at FROM article_state WHERE article_id = ?", (article_id,)
    ).fetchone()
    bookmarked = bool(row and row["bookmarked_at"])
    new_val = None if bookmarked else now_iso()
    conn.execute(
        """INSERT INTO article_state (article_id, bookmarked_at) VALUES (?, ?)
           ON CONFLICT(article_id) DO UPDATE SET bookmarked_at = ?""",
        (article_id, new_val, new_val),
    )
    return not bookmarked


def get_bookmarked(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """SELECT ea.*, a.url, a.source, a.region, a.published_at,
                      s.read_at, s.bookmarked_at, e.date AS edition_date
               FROM article_state s
               JOIN articles a ON a.id = s.article_id
               JOIN edition_articles ea ON ea.article_id = s.article_id
               JOIN editions e ON e.id = ea.edition_id
               WHERE s.bookmarked_at IS NOT NULL
               ORDER BY s.bookmarked_at DESC"""
        )
    )


# ── Search ────────────────────────────────────────────────────────────────


def search(conn: sqlite3.Connection, query: str, limit: int = 50) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """SELECT si.article_id, si.edition_id,
                      snippet(search_index, 1, '<mark>', '</mark>', '…', 24) AS snip,
                      ea.category, ea.rank, ea.significance, ea.headline, ea.summary,
                      a.url, a.source, a.region, a.published_at,
                      s.read_at, s.bookmarked_at, e.date AS edition_date
               FROM search_index si
               JOIN edition_articles ea
                 ON ea.article_id = si.article_id AND ea.edition_id = si.edition_id
               JOIN articles a ON a.id = si.article_id
               JOIN editions e ON e.id = si.edition_id
               LEFT JOIN article_state s ON s.article_id = si.article_id
               WHERE search_index MATCH ?
               ORDER BY bm25(search_index)
               LIMIT ?""",
            (query, limit),
        )
    )
