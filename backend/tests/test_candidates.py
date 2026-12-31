"""Integration tests for which articles get sent to Claude, on a real SQLite file.

Every candidate costs money, so an article should be judged for one edition only.
"""

from contextlib import closing

from app import db

HOUR = 1 / 24  # the fixtures take ages in days


def candidates(news_db, edition_id: int) -> set[int]:
    with closing(db.connect(news_db.path)) as conn:
        return set(db.unassigned_recent_article_ids(conn, edition_id, 48))


def test_articles_judged_for_the_last_edition_are_not_judged_again(news_db):
    printed = news_db.add_article("printed", collected=8.1 * HOUR)
    news_db.add_article("rejected", collected=8.1 * HOUR)
    # Only 8 hours apart, because editions are printed on demand.
    news_db.add_edition("2026-12-30", [printed], created=8 * HOUR)
    new = news_db.add_article("new")
    today = news_db.add_edition("2026-12-31", [], status="generating")
    assert candidates(news_db, today) == {new}


def test_collected_in_the_same_second_as_the_edition_counts_as_judged(news_db):
    news_db.add_article("rejected", collected=1)
    news_db.add_edition("2026-12-30", [], created=1)
    with closing(db.connect(news_db.path)) as conn, conn:
        conn.execute("UPDATE articles SET collected_at = (SELECT created_at FROM editions)")
    today = news_db.add_edition("2026-12-31", [], status="generating")
    assert candidates(news_db, today) == set()


def test_same_day_rebuild_reconsiders_todays_articles(news_db):
    reject = news_db.add_article("rejected-this-morning", collected=2 * HOUR)
    today = news_db.add_edition("2026-12-31", [], created=1 * HOUR)
    assert candidates(news_db, today) == {reject}


def test_a_failed_edition_does_not_use_up_its_articles(news_db):
    article = news_db.add_article("a", collected=20 * HOUR)
    news_db.add_edition("2026-12-30", [], status="failed", created=19 * HOUR)
    today = news_db.add_edition("2026-12-31", [], status="generating")
    assert candidates(news_db, today) == {article}


def test_window_is_exact_when_there_is_no_earlier_edition(news_db):
    # Several ages, so that some share the cutoff's calendar date at any time of
    # day: comparing mixed date formats used to let that whole date through.
    for hours in (48.1, 50, 55, 60, 71):
        news_db.add_article(f"old-{hours}", collected=hours * HOUR)
    recent = news_db.add_article("recent", collected=47.9 * HOUR)
    today = news_db.add_edition("2026-12-31", [], status="generating")
    assert candidates(news_db, today) == {recent}
