"""Integration tests for app/state.py against real SQLite files."""

import shutil

import pytest

from app.state import StateError, check, prune

TODAY = "2026-12-31"
YESTERDAY = "2026-12-30"


# ── prune ─────────────────────────────────────────────────────────────────


def test_prune_empties_reading_state(news_db):
    news_db.mark_read_and_bookmarked(news_db.add_article("a"))
    prune(news_db.path)
    assert news_db.query("SELECT * FROM article_state") == []


def test_prune_deletes_only_old_dated_unprinted_articles(news_db):
    printed = news_db.add_article("printed", collected=90, published=90)
    news_db.add_edition("2026-10-02", [printed])
    news_db.add_article("old-unprinted", collected=31, published=31)
    news_db.add_article("recent-unprinted", collected=29, published=29)
    # The collector lets undated entries past its lookback window, so our copy is
    # the only thing stopping them from coming back as "new".
    news_db.add_article("old-undated", collected=90, published=None)
    # Same for a feed item dated in the future (an upcoming event).
    news_db.add_article("future-dated", collected=90, published=-5)

    prune(news_db.path)

    assert {t for (t,) in news_db.query("SELECT title FROM articles")} == {
        "Title printed", "Title recent-unprinted", "Title old-undated", "Title future-dated",
    }
    assert news_db.query("SELECT headline FROM edition_articles") == [(f"Headline {printed}",)]


def test_prune_blanks_excerpts_after_a_week(news_db):
    news_db.add_article("old", collected=8)
    news_db.add_article("new", collected=6)
    prune(news_db.path)
    assert dict(news_db.query("SELECT title, feed_summary FROM articles")) == {
        "Title old": None, "Title new": "excerpt new",
    }


def test_prune_leaves_no_trace_in_the_file(news_db):
    # A plain DELETE only marks pages as free; the bytes stay readable to anyone
    # who downloads the public file. VACUUM rewrites it.
    for i in range(50):
        news_db.add_article(f"secret-{i}", collected=40, published=40)
    size_before = news_db.path.stat().st_size
    assert b"secret-7" in news_db.path.read_bytes()
    prune(news_db.path)
    assert b"secret-7" not in news_db.path.read_bytes()
    assert news_db.path.stat().st_size < size_before


def test_prune_twice_changes_nothing_more(news_db):
    news_db.add_edition(TODAY, [news_db.add_article("a")])
    prune(news_db.path)
    rows = news_db.query("SELECT * FROM articles")
    prune(news_db.path)
    assert news_db.query("SELECT * FROM articles") == rows


def test_prune_missing_file_raises_instead_of_creating_one(tmp_path):
    with pytest.raises(FileNotFoundError):
        prune(tmp_path / "typo.db")
    assert not (tmp_path / "typo.db").exists()


# ── check ─────────────────────────────────────────────────────────────────


@pytest.fixture
def previous(news_db, tmp_path):
    """The last saved DB (yesterday's edition only); news_db then moves on."""
    news_db.add_edition(YESTERDAY, [news_db.add_article("y")])
    path = tmp_path / "previous.db"
    shutil.copy(news_db.path, path)
    return path


def test_check_passes_on_a_good_db(news_db, previous):
    news_db.add_edition(TODAY, [news_db.add_article("t")])
    check(news_db.path, previous, TODAY)


def test_check_passes_when_rebuilding_the_same_day(news_db):
    news_db.add_edition(TODAY, [news_db.add_article("t")])
    check(news_db.path, news_db.path, TODAY)


def test_check_fails_without_todays_edition(news_db, previous):
    with pytest.raises(StateError, match="no complete edition"):
        check(news_db.path, previous, TODAY)


@pytest.mark.parametrize("status", ["generating", "failed", "empty"])
def test_check_fails_when_todays_edition_is_unfinished(news_db, previous, status):
    news_db.add_edition(TODAY, [news_db.add_article("t")], status=status)
    with pytest.raises(StateError, match="no complete edition"):
        check(news_db.path, previous, TODAY)


def test_check_fails_on_a_zero_story_edition(news_db, previous):
    news_db.add_edition(TODAY, [])
    with pytest.raises(StateError, match="0 stories"):
        check(news_db.path, previous, TODAY)


def test_check_fails_when_an_old_edition_is_missing(news_db, previous):
    news_db.add_edition(TODAY, [news_db.add_article("t")])
    news_db.query("DELETE FROM editions WHERE date = ?", YESTERDAY)
    # 1 edition before, 1 now: comparing counts alone would miss this.
    with pytest.raises(StateError, match=YESTERDAY):
        check(news_db.path, previous, TODAY)


def test_check_fails_when_reading_history_is_present(news_db, previous):
    article = news_db.add_article("t")
    news_db.add_edition(TODAY, [article])
    news_db.mark_read_and_bookmarked(article)
    with pytest.raises(StateError, match="reading history"):
        check(news_db.path, previous, TODAY)


def _damage_middle(path):
    data = bytearray(path.read_bytes())
    # Skip page 1 (header + schema) so the file still opens as SQLite.
    data[4096:] = b"\xff" * (len(data) - 4096)
    path.write_bytes(data)


@pytest.mark.parametrize(
    "damage",
    [
        lambda p: p.write_bytes(b"this is not a database" * 100),
        lambda p: p.write_bytes(p.read_bytes()[: p.stat().st_size // 2]),
        _damage_middle,
        lambda p: p.write_bytes(b""),
    ],
    ids=["not-sqlite", "truncated", "damaged-pages", "zero-bytes"],
)
@pytest.mark.parametrize("target", ["current", "previous"])
def test_check_fails_on_a_corrupt_file(news_db, previous, damage, target):
    news_db.add_edition(TODAY, [news_db.add_article("t")])
    damage(news_db.path if target == "current" else previous)
    with pytest.raises(StateError):
        check(news_db.path, previous, TODAY)


def test_check_missing_file_raises(news_db, tmp_path):
    news_db.add_edition(TODAY, [news_db.add_article("t")])
    with pytest.raises(FileNotFoundError):
        check(news_db.path, tmp_path / "typo.db", TODAY)
