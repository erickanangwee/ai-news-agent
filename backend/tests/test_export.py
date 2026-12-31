"""Integration tests for app/export.py: real SQLite in, real JSON files out."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import router
from app.export import export


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def out(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def api(news_db):
    # Only the router: importing app.main would run init_db() on the real DB.
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_export_matches_the_api(news_db, out, api):
    a, b, c = (news_db.add_article(s) for s in "abc")
    news_db.add_edition("2026-12-30", [a])
    news_db.add_edition("2026-12-31", [b, c])

    export(news_db.path, out)

    index = read(out / "index.json")
    assert [e["date"] for e in index] == ["2026-12-31", "2026-12-30"]  # newest first
    assert index == api.get("/api/editions").json()
    for date in ("2026-12-30", "2026-12-31"):
        assert read(out / "editions" / f"{date}.json") == api.get(f"/api/editions/{date}").json()


def test_search_file_holds_every_printed_story_newest_first(news_db, out):
    a, b, c = (news_db.add_article(s) for s in "abc")
    news_db.add_article("never-printed")
    news_db.add_edition("2026-12-30", [a])
    news_db.add_edition("2026-12-31", [b, c])
    export(news_db.path, out)
    assert [(r["edition_date"], r["article"]["id"]) for r in read(out / "search.json")] == [
        ("2026-12-31", b), ("2026-12-31", c), ("2026-12-30", a),
    ]


def test_unfinished_editions_are_left_out(news_db, out):
    for date, status in [("2026-12-29", "failed"), ("2026-12-30", "generating")]:
        news_db.add_edition(date, [news_db.add_article(status)], status=status)
    export(news_db.path, out)
    assert read(out / "index.json") == []
    assert read(out / "search.json") == []
    assert list(out.glob("editions/*")) == []


def test_empty_db_gives_an_empty_list(news_db, out):
    export(news_db.path, out)
    assert read(out / "index.json") == []


def test_reading_history_is_never_exported(news_db, out):
    article = news_db.add_article("a")
    news_db.add_edition("2026-12-31", [article])
    news_db.mark_read_and_bookmarked(article)
    export(news_db.path, out)
    [section] = read(out / "editions" / "2026-12-31.json")["sections"]
    [result] = read(out / "search.json")
    for story in (section["articles"][0], result["article"]):
        assert (story["read"], story["bookmarked"]) == (False, False)


def test_non_ascii_text_survives(news_db, out):
    # Windows' default encoding is not UTF-8, so this fails if one is not given.
    news_db.add_edition("2026-12-31", [news_db.add_article("a")])
    news_db.query("UPDATE editions SET briefing = ?", "Zürich — 人工智能")
    export(news_db.path, out)
    assert read(out / "editions" / "2026-12-31.json")["briefing"] == "Zürich — 人工智能"


def test_unsafe_link_raises_and_writes_nothing(news_db, out):
    news_db.add_edition("2026-12-30", [news_db.add_article("ok")])
    bad = news_db.add_article("bad", url="javascript:alert(1)")
    news_db.add_edition("2026-12-31", [bad])
    with pytest.raises(ValueError, match="javascript:"):
        export(news_db.path, out)
    assert not out.exists()


def test_missing_db_raises_instead_of_publishing_an_empty_site(tmp_path, out):
    with pytest.raises(FileNotFoundError):
        export(tmp_path / "typo.db", out)
    assert not out.exists()
