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
   app.export ──► JSON files ──► React broadsheet UI (localhost:3000)
```

Each edition selects ~40–60 stories (per-category caps, significance floor) across
seven sections: AI Labs & Companies, Research, Industry & Business, Open Source &
Tools, Policy & Society, Conferences & Events, General AI News.

Typical cost per edition: **roughly 10 cents** for ~300 new articles (an estimate; usage and estimated cost are printed after
every run). The trade-off for batch pricing is speed: the four stages each wait in
Anthropic's batch queue, usually a few minutes apiece. A stage that hasn't finished
after an hour is canceled and the run fails with a clear message.

## Setup (one time)

Requirements: [uv](https://docs.astral.sh/uv/), Node 22.12+ or 24+.

```bash
cd backend
cp .env.example .env      # then edit .env and paste your Anthropic API key
```

That's it. `uv run` and `start.sh` install the Python and Node packages themselves.

## Print an edition on GitHub

Open [Actions > Publish](https://github.com/erickanangwee/ai-news-agent/actions/workflows/publish.yml),
click **Run workflow**, and read it about 7 minutes later at
<https://erickanangwee.github.io/ai-news-agent/>. From a terminal: `gh workflow run publish.yml`.

Nothing runs on a schedule. A second run on the same (US Eastern) day makes no API call and
keeps that day's edition. Each run collects the last 36 hours, so news older than that is
missed if you skip a few days.

## Use it locally

Print today's edition (calls Claude, usually takes several minutes), then read it:

```bash
(cd backend && uv run python -m app.pipeline)   # from the project root, in Git Bash
./start.sh                                      # then open http://localhost:3000
```

`start.sh` makes no API calls. It exports `news.db` to JSON, builds the site and serves
it. The site is plain files, so run `start.sh` again after printing a new edition.

- **Today** — the latest edition: morning briefing, lead stories, sections
- **Archive** — every past edition by date
- **Bookmarks** — stories you starred (☆), with Export and Import buttons
- **Search** — stories containing every word you type, newest first. A word also matches
  longer words that start with it (`agent` finds `agents`)
- Clicking a headline opens the original source and dims the story as read

Read marks and bookmarks are stored in your browser, not in `news.db`. Clearing the
browser's site data deletes them, so use Export to keep a backup or move to another device.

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
uv run pytest                                   # free: no API calls, no network (use Git Bash)
uv run python scripts/compare_models.py         # BILLED: old vs new classifier on real articles

cd ../frontend
npm test                                        # search, bookmarks, import validation
npm run dev                                     # live reload on port 3000, for UI work
```

`npm run dev` shows the JSON from the last export and does not apply the
Content-Security-Policy. Check the final result with `./start.sh`.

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
    api.py, main.py     old FastAPI server, unused; removed in Session 6 of PLAN.md
scripts/save_state.sh   saves news.db to the public `data` branch
.github/workflows/
  publish.yml           prints an edition on demand + GitHub Pages (setup steps: PLAN.md, Session 4)
frontend/               Vite + React broadsheet UI
  src/
    api.ts              loads the exported JSON
    readingState.ts     read marks and bookmarks: storage, import validation
    search.ts           search and highlighting
```
