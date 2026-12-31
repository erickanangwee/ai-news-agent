"""Collect articles from RSS/Atom feeds, the arXiv API, and Hacker News.

Run standalone to check feed health:
    python -m app.collector --dry-run
"""

import argparse
import calendar
import hashlib
import html
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import feedparser
import httpx
import yaml

from . import db

SOURCES_PATH = Path(__file__).resolve().parent.parent / "sources.yaml"
ARXIV_API = "https://export.arxiv.org/api/query"
DEFAULT_LOOKBACK_HOURS = 36
FETCH_TIMEOUT = 25.0

USER_AGENT = "ai-news-agent/1.0 (personal news reader)"

# Word-boundary keyword prefilter for broad (non-AI-specific) feeds
AI_KEYWORDS = re.compile(
    r"\b(ai|a\.i\.|artificial intelligence|machine learning|deep learning|"
    r"llms?|large language|gpt|chatgpt|claude|gemini|llama|copilot|"
    r"openai|anthropic|deepmind|deepseek|mistral|hugging ?face|nvidia|qwen|"
    r"neural|transformer|generative|agentic|chatbot|foundation model|"
    r"diffusion model|reinforcement learning|superintelligence|agi)\b",
    re.IGNORECASE,
)

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref"}


def clean_text(text: str, limit: int = 600) -> str:
    text = html.unescape(TAG_RE.sub(" ", text or ""))
    text = WS_RE.sub(" ", text).strip()
    return text[:limit]


def canonical_url(url: str) -> str:
    p = urlparse(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(p.query) if k not in TRACKING_PARAMS])
    path = p.path.rstrip("/")
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", query, ""))


def is_web_url(url: str) -> bool:
    """True for http/https links with a host. Feeds are untrusted, and the page
    uses these as `href`, where `javascript:` would run code when clicked."""
    try:
        p = urlparse(url)  # lowercases the scheme; drops tabs/newlines like browsers do
    except ValueError:  # e.g. "http://[broken"
        return False
    return p.scheme in ("http", "https") and bool(p.netloc)


def url_hash(url: str) -> str:
    return hashlib.sha1(canonical_url(url).encode()).hexdigest()


def entry_published(entry: Any) -> Optional[str]:
    for attr in ("published_parsed", "updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc).isoformat(
                timespec="seconds"
            )
    return None


def within_window(published_at: Optional[str], cutoff: datetime) -> bool:
    if published_at is None:
        return True  # undated entries pass; dedupe stops repeats across runs
    return datetime.fromisoformat(published_at) >= cutoff


def normalize_entry(entry: Any, source: str, region: Optional[str], hint: Optional[str]) -> Optional[dict]:
    link = getattr(entry, "link", None)
    title = clean_text(getattr(entry, "title", ""), 300)
    if not link or not title or not is_web_url(link):
        return None
    return {
        "url": link,
        "url_hash": url_hash(link),
        "title": title,
        "source": source,
        "region": region,
        "category_hint": hint,
        "feed_summary": clean_text(getattr(entry, "summary", "")),
        "published_at": entry_published(entry),
    }


def fetch_feed(client: httpx.Client, url: str) -> Any:
    resp = client.get(url, timeout=FETCH_TIMEOUT, follow_redirects=True)
    resp.raise_for_status()
    return feedparser.parse(resp.content)


def collect_rss(client: httpx.Client, feed_cfg: dict, cutoff: datetime) -> tuple[list[dict], Optional[str]]:
    """Returns (articles, error). Error is a message string when the feed failed."""
    try:
        parsed = fetch_feed(client, feed_cfg["url"])
    except Exception as e:
        return [], f"{type(e).__name__}: {e}"
    if parsed.bozo and not parsed.entries:
        return [], f"unparseable feed ({parsed.get('bozo_exception')})"

    ai_only = feed_cfg.get("ai_only", False)
    articles = []
    for entry in parsed.entries:
        a = normalize_entry(entry, feed_cfg["name"], feed_cfg.get("region"), feed_cfg.get("category_hint"))
        if a is None or not within_window(a["published_at"], cutoff):
            continue
        if ai_only and not AI_KEYWORDS.search(a["title"] + " " + (a["feed_summary"] or "")):
            continue
        articles.append(a)
    return articles, None


def collect_arxiv(client: httpx.Client, cfg: dict, cutoff: datetime) -> tuple[list[dict], Optional[str]]:
    articles: list[dict] = []
    errors = []
    for cat in cfg.get("categories", []):
        params = {
            "search_query": f"cat:{cat}",
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": cfg.get("max_results", 150),
        }
        try:
            resp = client.get(ARXIV_API, params=params, timeout=FETCH_TIMEOUT)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
        except Exception as e:
            errors.append(f"{cat}: {type(e).__name__}: {e}")
            continue
        for entry in parsed.entries:
            a = normalize_entry(entry, f"arXiv {cat}", "Global", "research")
            if a and within_window(a["published_at"], cutoff):
                articles.append(a)
    return articles, "; ".join(errors) if errors else None


def collect_hackernews(client: httpx.Client, cfg: dict, cutoff: datetime) -> tuple[list[dict], Optional[str]]:
    feed_cfg = {"name": "Hacker News", "url": cfg["url"], "region": "Global",
                "category_hint": None, "ai_only": True}
    return collect_rss(client, feed_cfg, cutoff)


def collect_all(lookback_hours: int = DEFAULT_LOOKBACK_HOURS, verbose: bool = False) -> list[dict]:
    """Fetch every configured source. Returns normalized, de-duplicated articles."""
    cfg = yaml.safe_load(SOURCES_PATH.read_text(encoding="utf-8"))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)

    jobs: list[tuple[str, Any]] = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}) as client:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {}
            for feed in cfg.get("feeds", []):
                futures[pool.submit(collect_rss, client, feed, cutoff)] = feed["name"]
            if cfg.get("arxiv"):
                futures[pool.submit(collect_arxiv, client, cfg["arxiv"], cutoff)] = "arXiv"
            hn = cfg.get("hackernews") or {}
            if hn.get("enabled"):
                futures[pool.submit(collect_hackernews, client, hn, cutoff)] = "Hacker News"

            for fut in as_completed(futures):
                jobs.append((futures[fut], fut.result()))

    all_articles: list[dict] = []
    for name, (articles, error) in sorted(jobs):
        if verbose:
            status = f"ERROR — {error}" if error else f"{len(articles)} articles"
            print(f"  {name:<28} {status}")
        all_articles.extend(articles)

    # In-batch dedupe (same story syndicated across feeds): by url_hash, then title
    seen_hashes: set[str] = set()
    seen_titles: set[str] = set()
    unique: list[dict] = []
    for a in all_articles:
        tkey = a["title"].strip().lower()
        if a["url_hash"] in seen_hashes or tkey in seen_titles:
            continue
        seen_hashes.add(a["url_hash"])
        seen_titles.add(tkey)
        unique.append(a)
    return unique


def collect_and_store(lookback_hours: int = DEFAULT_LOOKBACK_HOURS, verbose: bool = False) -> list[int]:
    """Collect, drop anything already in the DB, store the rest. Returns new article ids."""
    articles = collect_all(lookback_hours, verbose=verbose)
    db.init_db()
    with db.connect() as conn:
        known = db.known_url_hashes(conn)
        titles = db.recent_titles(conn)
        fresh = [
            a for a in articles
            if a["url_hash"] not in known and a["title"].strip().lower() not in titles
        ]
        new_ids = db.insert_articles(conn, fresh)
    if verbose:
        print(f"\nCollected {len(articles)} unique articles; {len(new_ids)} new (rest already seen).")
    return new_ids


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect AI news articles")
    parser.add_argument("--dry-run", action="store_true", help="fetch and report, don't write to DB")
    parser.add_argument("--hours", type=int, default=DEFAULT_LOOKBACK_HOURS)
    args = parser.parse_args()

    print(f"Collecting (lookback {args.hours}h)...\n")
    if args.dry_run:
        articles = collect_all(args.hours, verbose=True)
        print(f"\nTotal unique articles in window: {len(articles)}")
    else:
        collect_and_store(args.hours, verbose=True)


if __name__ == "__main__":
    sys.exit(main())
