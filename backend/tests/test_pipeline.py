"""Integration tests for `app.pipeline --if-missing` against a real SQLite file.

Collecting is the pipeline's first step, before any API call. Replacing it with
an exception shows whether the pipeline started, with no network and no cost.
"""

from datetime import date, timedelta

import pytest

from app import pipeline


class PipelineStarted(Exception):
    pass


@pytest.fixture(autouse=True)
def stop_at_first_step(monkeypatch):
    def started(*args, **kwargs):
        raise PipelineStarted

    monkeypatch.setattr(pipeline.collector, "collect_and_store", started)


TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()


def test_if_missing_skips_when_today_is_complete(news_db):
    news_db.add_edition(TODAY, [news_db.add_article("a")])
    pipeline.main(["--if-missing"])


@pytest.mark.parametrize("status", ["failed", "generating", "empty"])
def test_if_missing_runs_when_today_is_unfinished(news_db, status):
    news_db.add_edition(TODAY, [news_db.add_article("a")], status=status)
    with pytest.raises(PipelineStarted):
        pipeline.main(["--if-missing"])


def test_if_missing_runs_when_only_yesterday_exists(news_db):
    news_db.add_edition(YESTERDAY, [news_db.add_article("a")])
    with pytest.raises(PipelineStarted):
        pipeline.main(["--if-missing"])


def test_if_missing_runs_on_a_brand_new_db(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline.db, "DB_PATH", tmp_path / "new.db")
    with pytest.raises(PipelineStarted):
        pipeline.main(["--if-missing"])


def test_without_the_flag_a_complete_edition_is_rebuilt(news_db):
    news_db.add_edition(TODAY, [news_db.add_article("a")])
    with pytest.raises(PipelineStarted):
        pipeline.main([])
