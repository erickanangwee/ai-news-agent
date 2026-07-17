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
   Agent pipeline (Anthropic API, structured outputs)
   1. Classifier  claude-haiku-4-5   relevance filter + category, batched
   2. Editor      claude-sonnet-5    neutral significance scoring (1-10)
   3. Summarizer  claude-haiku-4-5   headline + "what/why it matters"
   4. Briefing    claude-sonnet-5    front-page editor's note
                     │
                     ▼
   FastAPI ◄──────── React broadsheet UI (localhost:8010)
```

Each edition selects ~40–60 stories (per-category caps, significance floor) across
seven sections: AI Labs & Companies, Research, Industry & Business, Open Source &
Tools, Policy & Society, Conferences & Events, General AI News.

Typical cost per edition: **a few cents** (usage is printed after every run).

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
a fresh paper appears in a minute or two.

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
```

## Customizing

- **Sources** — edit `backend/sources.yaml` (add/remove feeds; `ai_only: true` applies
  a keyword prefilter to broad feeds; arXiv categories and volume are at the top).
- **Edition shape** — `backend/app/pipeline.py`: `TARGET_TOTAL`, `MIN_SIGNIFICANCE`,
  `CATEGORY_CAPS`, lookback windows.
- **Editorial voice** — the system prompts live in `backend/app/agents/*.py`.
- **Models** — `backend/app/agents/__init__.py` (`MODEL_FAST`, `MODEL_SMART`).

## Project layout

```
backend/
  sources.yaml          curated feed list
  app/
    collector.py        feed fetching, normalization, dedupe
    pipeline.py         orchestrator: collect → classify → rank → summarize → brief
    agents/             the four Claude agents (structured outputs via messages.parse)
    db.py               SQLite schema + queries (FTS5 search)
    api.py, main.py     FastAPI routes + static serving
frontend/               Vite + React broadsheet UI
```
