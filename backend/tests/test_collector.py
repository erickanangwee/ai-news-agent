"""Unit tests for the collector's link check (pure functions, no network)."""

import feedparser
import pytest

from app.collector import is_web_url, normalize_entry


@pytest.mark.parametrize("url", [
    "https://example.com/a", "http://example.com", "HTTPS://Example.com/a",
    " https://example.com/a ",
])
def test_web_links_are_accepted(url):
    assert is_web_url(url)


@pytest.mark.parametrize("url", [
    "javascript:alert(1)",
    "JaVaScRiPt:alert(1)",
    "  javascript:alert(1)",
    "java\nscript:alert(1)",    # browsers ignore newlines and tabs inside a scheme
    "javascript://example.com/%0aalert(1)",
    "data:text/html,<script>alert(1)</script>",
    "DATA:text/html,x",
    "file:///etc/passwd",
    "ftp://example.com/a",
    "//example.com/a",
    "/relative/path",
    "https:///no-host",
    "http://[broken",           # urlparse raises ValueError on this one
    "",
])
def test_other_links_are_rejected(url):
    assert not is_web_url(url)


def _entry(link):
    return feedparser.FeedParserDict(link=link, title="A title")


def test_normalize_entry_drops_unsafe_links_and_keeps_safe_ones():
    assert normalize_entry(_entry("javascript:alert(1)"), "S", None, None) is None
    # One malformed link must cost one story, not crash the whole run.
    assert normalize_entry(_entry("http://[broken"), "S", None, None) is None
    assert normalize_entry(_entry("https://example.com/a"), "S", None, None)["title"] == "A title"
