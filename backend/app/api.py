"""API routes: editions, generation, reading state, and search."""

import sqlite3
import threading
import traceback
from typing import Optional

import anthropic
from fastapi import APIRouter, HTTPException, Query

from . import db, pipeline
from .export import edition_out, edition_summary, row_to_article
from .models import (
    CATEGORY_LABELS,
    ArticleOut,
    EditionOut,
    EditionSummaryOut,
    GenerateStatus,
    SearchResultOut,
)

router = APIRouter(prefix="/api")

# In-process generation state (single-user local app)
_gen_lock = threading.Lock()
_gen_state = GenerateStatus(running=False)


# ── Editions ──────────────────────────────────────────────────────────────


def _load_edition(conn: sqlite3.Connection, edition: sqlite3.Row) -> EditionOut:
    rows = db.get_edition_articles(conn, edition["id"])
    return edition_out(edition, [row_to_article(r) for r in rows])


@router.get("/editions", response_model=list[EditionSummaryOut])
def list_editions():
    with db.connect() as conn:
        return [edition_summary(r) for r in db.list_editions(conn)]


@router.get("/editions/latest", response_model=Optional[EditionOut])
def latest_edition():
    with db.connect() as conn:
        edition = db.get_latest_edition(conn)
        if edition is None:
            return None
        return _load_edition(conn, edition)


@router.get("/editions/{date}", response_model=EditionOut)
def get_edition(date: str):
    with db.connect() as conn:
        edition = db.get_edition_by_date(conn, date)
        if edition is None:
            raise HTTPException(404, f"No edition for {date}")
        return _load_edition(conn, edition)


# ── Generation ────────────────────────────────────────────────────────────


def _friendly_error(e: Exception) -> str:
    """Turn an SDK exception into something the reader can act on.

    Branches on the typed exception classes and status codes rather than the
    message text: the class hierarchy is the SDK's stable contract, the exact
    wording of `str(e)` is not. Anything unrecognized falls through unchanged so
    we never hide a real error behind a guess.
    """
    if isinstance(e, anthropic.APIStatusError):
        if e.status_code == 529:
            return (
                "Anthropic's API is temporarily overloaded — this is on their "
                "side, not a problem with your key or this app. Wait a minute "
                "and generate again."
            )
        if e.status_code == 429:
            return (
                "Hit the rate limit for your API key. Wait a minute and "
                "generate again."
            )
        if e.status_code == 401:
            return "ANTHROPIC_API_KEY was rejected. Check the key in backend/.env."
        if e.status_code >= 500:
            return (
                f"Anthropic API server error ({e.status_code}). Transient — "
                "generating again should work."
            )
        return f"Anthropic API rejected the request ({e.status_code}): {e.message}"
    if isinstance(e, anthropic.APIConnectionError):
        return "Could not reach the Anthropic API. Check your network connection."
    return str(e)


def _run_pipeline() -> None:
    global _gen_state
    try:
        def report(stage: str, detail: str) -> None:
            _gen_state.stage = stage
            _gen_state.detail = detail

        edition_date = pipeline.generate_edition(progress=report)
        _gen_state.edition_date = edition_date
        _gen_state.stage = "done"
    except Exception as e:
        # Full traceback still goes to the server log; the UI gets the short version.
        traceback.print_exc()
        _gen_state.error = _friendly_error(e)
        _gen_state.stage = "failed"
    finally:
        _gen_state.running = False


@router.post("/generate", response_model=GenerateStatus)
def generate():
    global _gen_state
    with _gen_lock:
        if _gen_state.running:
            return _gen_state
        _gen_state = GenerateStatus(running=True, stage="starting", detail=None)
        threading.Thread(target=_run_pipeline, daemon=True).start()
    return _gen_state


@router.get("/generate/status", response_model=GenerateStatus)
def generate_status():
    return _gen_state


# ── Reading state ─────────────────────────────────────────────────────────


@router.post("/articles/{article_id}/read")
def mark_read(article_id: int):
    with db.connect() as conn:
        db.mark_read(conn, article_id)
    return {"ok": True}


@router.post("/articles/{article_id}/bookmark")
def toggle_bookmark(article_id: int):
    with db.connect() as conn:
        bookmarked = db.toggle_bookmark(conn, article_id)
    return {"bookmarked": bookmarked}


@router.get("/bookmarks", response_model=list[SearchResultOut])
def bookmarks():
    with db.connect() as conn:
        rows = db.get_bookmarked(conn)
        return [
            SearchResultOut(
                article=row_to_article(r), edition_date=r["edition_date"], snippet=""
            )
            for r in rows
        ]


# ── Search ────────────────────────────────────────────────────────────────


@router.get("/search", response_model=list[SearchResultOut])
def search(q: str = Query(min_length=2)):
    with db.connect() as conn:
        try:
            rows = db.search(conn, q)
        except sqlite3.OperationalError:
            # FTS5 syntax error from user input (unbalanced quotes etc.) — retry quoted
            rows = db.search(conn, '"' + q.replace('"', "") + '"')
        return [
            SearchResultOut(
                article=ArticleOut(
                    id=r["article_id"],
                    url=r["url"],
                    source=r["source"],
                    region=r["region"],
                    published_at=r["published_at"],
                    headline=r["headline"],
                    summary=r["summary"],
                    category=r["category"],
                    category_label=CATEGORY_LABELS.get(r["category"], r["category"]),
                    rank=r["rank"],
                    significance=r["significance"],
                    read=bool(r["read_at"]),
                    bookmarked=bool(r["bookmarked_at"]),
                ),
                edition_date=r["edition_date"],
                snippet=r["snip"],
            )
            for r in rows
        ]
