# The AI Times: my personal AI newspaper

My local multi-agent system that collects AI news from ~25 curated worldwide sources
(arXiv, lab blogs, global tech media, Hacker News), then uses a pipeline of Claude
agents to filter, categorize, rank, and summarize them into a daily broadsheet-style
edition I read in my browser.

## How it works

```
sources.yaml ──► Collector (RSS/Atom + arXiv API)
                     │  normalize + dedupe
                     ▼
                 SQLite (news.db)
                     │
                     ▼
   Agent pipeline (Anthropic Message Batches API, structured outputs)
   1. Classifier  claude-haiku-5-5    relevance filter + category
   2. Editor      claude-sonnet-5-5   neutral significance scoring (1-10)
   3. Summarizer  claude-haiku-5-5    headline + "what/why it matters"
   4. Briefing    claude-sonnet-5-5   front-page editor's note
   Each stage is one Message Batch (50% off list price); models and effort
   levels live in the STAGES table in backend/app/agents/__init__.py.
                     │
                     ▼
   FastAPI ◄──────── React broadsheet UI (localhost:8010)
```

Each edition selects ~40–60 stories (per-category caps, significance floor) across
seven sections: AI Labs & Companies, Research, Industry & Business, Open Source &
Tools, Policy & Society, Conferences & Events, General AI News.

Typical cost per edition: **a cent or two** (usage and estimated cost are printed after
every run). The trade-off for batch pricing is speed: the four stages each wait in
Anthropic's batch queue, usually a few minutes apiece. A stage that hasn't finished
after an hour is canceled and the run fails with a clear message.

## Setup (one time)

Requirements: [uv](https://docs.astral.sh/uv/), Node 18+.

```bash
cd backend
cp .env.example .env      # then edit .env and paste your Anthropic API key
```

That's it — `start.sh` handles the rest (uv environment, frontend build).

## Daily use

```bash
./start.sh                # from the project root (Git Bash / WSL)
```

The script syncs the uv environment, builds the frontend on first run
(`./start.sh --rebuild` forces a rebuild after frontend changes), and starts the
server. Open **http://localhost:8010** and press **Generate Edition**. The masthead shows
live progress (Collecting → Classifying → Ranking → Summarizing → Writing briefing);
each stage waits on Anthropic's batch queue, so a fresh paper usually takes several
minutes.

- **Today** — the latest edition: morning briefing, lead stories, sections
- **Archive** — every past edition by date
- **Bookmarks** — stories you starred (☆)
- **Search** — full-text search across all editions ever printed
- Clicking a headline opens the original source and dims the story as read

Re-generating on the same day rebuilds today's edition with anything new; already-seen
articles are deduplicated, so re-runs are cheap.

### CLI alternatives

```bash
cd backend
uv run python -m app.collector --dry-run   # check feed health, no writes
uv run python -m app.pipeline              # build today's edition from the terminal
uv run python -m app.pipeline --if-missing # same, but does nothing if today's is complete
uv run python -m app.export                # write the editions as JSON to frontend/public/data
```

For the hosted version (see `PLAN.md`). `prune` permanently deletes read marks and
bookmarks, so run it on a copy, never on the `news.db` you read from:

```bash
cp news.db copy.db
uv run python -m app.state prune copy.db
uv run python -m app.state check copy.db --previous news.db   # needs today's edition
```

## Customizing

- **Sources** — edit `backend/sources.yaml` (add/remove feeds; `ai_only: true` applies
  a keyword prefilter to broad feeds; arXiv categories and volume are at the top).
- **Edition shape** — `backend/app/pipeline.py`: `TARGET_TOTAL`, `MIN_SIGNIFICANCE`,
  `CATEGORY_CAPS`, lookback windows.
- **Editorial voice** — the system prompts live in `backend/app/agents/*.py`.
- **Models & effort** — the `STAGES` table in `backend/app/agents/__init__.py` (add a
  `PRICES` row for any new model; a unit test enforces this).

## Tests

```bash
cd backend
uv run pytest                                   # free: no API calls, no network
uv run python scripts/compare_models.py         # BILLED: old vs new classifier on real articles
```

## Project layout

```
backend/
  sources.yaml          curated feed list
  app/
    collector.py        feed fetching, normalization, dedupe
    pipeline.py         orchestrator: collect → classify → rank → summarize → brief
    agents/             the four Claude agents (structured outputs via messages.parse)
    state.py            prunes and checks news.db before it is published
    export.py           turns news.db into static JSON
    db.py               SQLite schema + queries (FTS5 search)
    api.py, main.py     FastAPI routes + static serving
frontend/               Vite + React broadsheet UI
```
