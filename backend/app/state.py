"""Prepare news.db for the public `data` branch: prune it, then check it.

What: `prune` strips private and bulky data; `check` refuses a DB that is
      damaged, private, or worse than the one it would replace.
Why:  GitHub's runners are wiped after every job, so news.db is saved to a
      public branch with no history. A bad save would overwrite the only good
      copy, and an unpruned one would publish reading history.
Where: publish.yml runs both after app.pipeline and before saving the DB.

    python -m app.state prune news.db
    python -m app.state check news.db --previous previous.db
"""

import argparse
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import db

# Must stay longer than the pipeline's 48 h candidate window, which still reads
# excerpts, and its 36 h lookback, which could re-collect a deleted story.
EXCERPT_DAYS = 7
UNPRINTED_DAYS = 30


class StateError(Exception):
    """The DB must not replace the saved copy (reason in the message)."""


def _cutoff(days: int) -> str:
    # Built in Python to match the format db.now_iso() stores. SQLite's own
    # datetime() puts a space where these have a "T", which skews comparisons.
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


def prune(path: Path) -> None:
    """Remove reading history, old excerpts and old unprinted articles, in place.

    Destroys bookmarks and read marks: run it on a copy of a DB you read from.
    """
    with closing(db.connect_existing(path)) as conn:
        with conn:  # one transaction: all of it or none of it
            conn.execute("DELETE FROM article_state")
            conn.execute(
                "UPDATE articles SET feed_summary = NULL WHERE collected_at < ?",
                (_cutoff(EXCERPT_DAYS),),
            )
            # Testing published_at as well keeps undated articles (NULL < x is
            # not true) and future-dated ones. The collector's lookback lets
            # both through, so our row is all that stops them returning as new.
            conn.execute(
                """DELETE FROM articles
                   WHERE collected_at < :cutoff AND published_at < :cutoff
                     AND NOT EXISTS (SELECT 1 FROM edition_articles ea
                                     WHERE ea.article_id = articles.id)""",
                {"cutoff": _cutoff(UNPRINTED_DAYS)},
            )
        # DELETE leaves the old bytes in the file; VACUUM rewrites it without
        # them. It cannot run inside a transaction.
        conn.execute("VACUUM")


def _story_counts(path: Path) -> dict[str, int]:
    """{date: number of stories} for each complete edition in an undamaged DB."""
    with closing(db.connect_existing(path)) as conn:
        try:
            problems = [r[0] for r in conn.execute("PRAGMA integrity_check")]
            if problems != ["ok"]:
                raise StateError(f"{path} is damaged: {problems[0]}")
            # Count the rows themselves rather than trust editions.article_count.
            return dict(
                tuple(r) for r in conn.execute(
                    """SELECT e.date, COUNT(ea.article_id)
                       FROM editions e LEFT JOIN edition_articles ea ON ea.edition_id = e.id
                       WHERE e.status = 'complete' GROUP BY e.id"""
                )
            )
        except sqlite3.DatabaseError as e:
            raise StateError(f"{path} is damaged or not a news DB: {e}") from e


def check(path: Path, previous: Path, today: str) -> None:
    """Raise StateError unless `path` is fit to replace `previous`."""
    current = _story_counts(path)
    if today not in current:
        raise StateError(f"no complete edition for {today}")
    if current[today] == 0:
        raise StateError(f"the edition for {today} has 0 stories")

    # Compare dates, not totals: losing one old edition while gaining today's
    # leaves the total unchanged.
    missing = sorted(_story_counts(previous).keys() - current.keys())
    if missing:
        raise StateError(f"editions in the saved DB are missing: {', '.join(missing)}")

    with closing(db.connect_existing(path)) as conn:
        if conn.execute("SELECT COUNT(*) FROM article_state").fetchone()[0]:
            raise StateError("reading history is present; run prune first")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prune and check news.db before saving it")
    commands = parser.add_subparsers(dest="command", required=True)
    # The path has no default, so a bare `prune` can't wipe your own bookmarks.
    p = commands.add_parser("prune", help="remove private and bulky data, in place")
    p.add_argument("db", type=Path)
    c = commands.add_parser("check", help="exit 1 if the DB is unfit to save")
    c.add_argument("db", type=Path)
    c.add_argument("--previous", type=Path, required=True, help="the last saved DB")
    args = parser.parse_args()

    if args.command == "prune":
        before = args.db.stat().st_size
        prune(args.db)
        print(f"Pruned {args.db}: {before:,} -> {args.db.stat().st_size:,} bytes")
    else:
        try:
            # date.today(), like the pipeline: both follow the job's TZ setting.
            check(args.db, args.previous, date.today().isoformat())
        except StateError as e:
            raise SystemExit(f"check failed: {e}")
        print(f"{args.db} is fit to save")


if __name__ == "__main__":
    main()
