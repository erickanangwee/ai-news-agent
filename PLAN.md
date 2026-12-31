# Master plan: host The AI Times on GitHub Actions + Pages

Written 2026-12-31. Run each session below in a new Claude session
("do Session N of PLAN.md"). Tick its boxes before starting the next one.

## 1. Goal and constraints

**Goal** (changed 2026-12-31 from "every morning"): a new edition appears when I start one, at
`https://erickanangwee.github.io/ai-news-agent/` with the laptop off.

- Hosting cost $0; Claude API cost unchanged (the README said a cent or two per edition; it is more, see Session 4).
- The site and repo are public. The API key and reading history are not.
- One user. No accounts, no server.

**Not goals:** live progress in the browser, automatic sync between devices.

## 2. Architecture

```
GitHub Actions, on "Run workflow" (or a push to main)
  build job (a push runs only steps 1, 2, 6 and 7)
    1. run tests
    2. restore news.db            <── `data` branch
    3. app.pipeline --if-missing  ──► Claude API
    4. app.state: prune + check
    5. save news.db               ──► `data` branch
    6. app.export                 ──► JSON files
    7. vite build                 ──► HTML/JS + JSON = one folder
  deploy job
    8. publish that folder        ──► GitHub Pages ──► your browser
                                                       (localStorage: read marks, bookmarks)
```

| Component | What it does | Why it is needed |
|---|---|---|
| `app/pipeline.py` (exists) | Collects, classifies, ranks, summarizes | The actual agent; barely changes |
| `app/state.py` (new) | Prunes and sanity-checks `news.db` | The DB becomes public and must stay small and valid |
| `scripts/save_state.sh` (new) | Pushes `news.db` to the `data` branch | Runners are wiped after every job |
| `app/export.py` (new) | Turns the DB into static JSON | Pages cannot run FastAPI or SQLite |
| `frontend/` (changed) | Reads JSON; keeps reading state in the browser | There is no API to call |
| `.github/workflows/publish.yml` (new) | Runs everything on demand | Replaces the laptop |

**Exported files:** `data/index.json` (edition list, newest first),
`data/editions/<date>.json` (same shape as today's `EditionOut`), and
`data/search.json`. Keeping the existing shapes means the page components hardly change.

**FastAPI:** the frontend will have one data path, static JSON, both locally and
hosted. Supporting two would double the testing for one reader. FastAPI stays in the
repo, unused, until Session 6 so there is a way back.

## 3. Drawbacks and the fix chosen for each

### Raised in our discussion

The two schedule rows no longer apply: since 2026-12-31 runs are started by hand.

| Drawback | Fix | Why this one, and what was rejected |
|---|---|---|
| **Repo becomes public** | Scan the full history with `gitleaks` right before the switch; turn on GitHub secret scanning and push protection after it | Deleting a secret from the latest commit leaves it in history. A pattern search of all 6 commits on 2026-12-31 found nothing, but a dedicated scanner knows many more formats. Rejected: GitHub Pro, since the site would be public anyway. |
| **Runs delayed or dropped** | Schedule at 05:17, plus a backup at 08:47. `--if-missing` makes the backup do nothing if today's edition exists | Busy times include the start of every hour, so use an odd minute. Two attempts are only safe if repeating is harmless, which is what `--if-missing` provides. Rejected: an outside cron service, which needs a GitHub token stored elsewhere. |
| **Schedule disabled after 60 days without activity** | The daily push to `data` should count as activity; check on day 61 | *Assumption:* GitHub's docs do not define "activity" or say other branches count. If it gets disabled, re-enable it with one click. Rejected for now: a keep-alive action, which is third-party code with write access for a problem we may not have. |
| **Runner clock is UTC, so wrong edition date** | `timezone: America/New_York` on the schedule and `TZ: America/New_York` on the job | They fix different things: the first sets when it runs, the second sets what `date.today()` returns. No Python change. Rejected: `ZoneInfo` in code, which needs an extra package on Windows. |
| **Runner disk is wiped** | Keep `news.db` on a `data` branch holding one commit, force-pushed each time | Committing a changed binary daily would add a full copy to history every day. Rejected: Actions cache and artifacts (both expire), and a hosted DB (another account and secret). Trade-off: no history of the DB, so a check runs before each overwrite. |
| **Unprotected `POST /api/generate` could spend credits** | Remove the endpoint. The manual trigger becomes "Run workflow", which requires write access to the repo | Code that does not exist cannot be attacked. Rejected: writing our own login. |
| **API key exposure** | New key in its own Anthropic workspace with a monthly spend limit (suggest $5). Stored as a GitHub *environment* secret limited to `main`, and passed only to the pipeline step | Layers: hard to leak, and cheap if leaked. A separate key can be revoked without breaking local use. |
| **A sleeping host kills generation midway** | The pipeline runs as the job's foreground process | The job stays alive until the process exits. Four stages x 1 h maximum each = 4 h, so `timeout-minutes: 270`, under GitHub's 6 h limit. |
| **Read marks and bookmarks do not sync** | `localStorage`, plus Export/Import buttons on the Bookmarks page | Covers moving devices and backups. Rejected: sync through a GitHub Gist, which would put a write token in the browser. |
| **No SQLite search** | Search `search.json` in the browser, loaded only on the Search page | A plain "every word appears" match is enough for this size and adds no library. Trade-off: simpler ranking (newest first). Revisit if the file passes 5 MB. |

### Found while reading the code

| Problem | Fix | Why |
|---|---|---|
| `SearchPage.tsx` inserts snippets with `dangerouslySetInnerHTML`. The text comes from outside feeds via Claude, so a crafted story could run script on the page | Highlight matches with React elements | React escapes text automatically, so the whole class of bug disappears. |
| Feed links are used as `href` unchecked, so `javascript:` links are possible | Accept only `http`/`https` in the collector; the exporter raises on anything else | Stop bad data at the boundary, then verify before publishing. All 696 current URLs are fine. |
| `news.db` contains your reading history (`article_state`) | `prune` empties that table before saving | The `data` branch is public. |
| The DB is 954 KB after 3 editions. GitHub blocks files over 100 MiB | `prune` also blanks feed excerpts after 7 days and deletes articles over 30 days old that were never printed, then runs `VACUUM` | At this rate daily runs would reach the limit in about a year. It also avoids republishing other sites' text. The 36 h lookback stops deleted, dated stories returning. |
| A failed run leaves today's edition cleared | Save the DB only after success and checks | The live site keeps yesterday's paper, and the next run starts from the last good DB. |
| An edition can finish with 0 stories | `check` rejects it | Better a failed run and an email than a blank front page. |
| Pages does not know routes like `/archive`, so refreshing gives a 404 | `HashRouter` (`/#/archive`) | One-line change. Rejected: copying `index.html` to `404.html`, which works but returns a 404 status. |
| The site lives under `/ai-news-agent/`, not `/` | Vite `base: "./"` | Relative paths work both locally and on Pages. |
| All your Pages projects share one origin, so they share `localStorage` | Prefix keys with `ai-times:` | Avoids collisions with your other projects. |

### Accepted, not fixed

- Some feeds may block GitHub's IP addresses. **Session 1 tests this first** because it
  could sink the plan.
- Anyone can read the site. A `noindex` tag asks search engines to skip it; that is a
  request, not access control.

## 4. Sessions

In every session: write the tests, watch them fail for the right reason, then implement.
You do all commits and pushes.

### Session 1: Can GitHub's runners reach the feeds?

Riskiest assumption first, while the repo is still private. No API key, no cost beyond
included Actions minutes.

- [x] Locally run `uv run python -m app.collector --dry-run --hours 720` and save the output as a
      baseline (`backend/feed-baseline.txt`). 30 days instead of 36 h, because over 36 h ten
      sources showed 0 articles, which looks the same as being blocked.
- [x] Add a temporary `.github/workflows/feed-check.yml` (manual trigger only) running the same command.
- [x] You push it to `main` and run it from the Actions tab.
- [x] Compare source by source. Drop or replace blocked feeds in `sources.yaml`.

**Baseline, 2026-12-31:** 21 of 23 sources returned articles. VentureBeat is already blocked
locally (429, a bot challenge), and The Gradient has no articles in the window. Neither counts
towards the 80%, so the runner needs at least 17 of 21, including arXiv.

**Result, 2026-12-31: passed, 20 of 21**, including arXiv (run 52970644808). Import AI failed
because Substack returns 403 to the runner, so it now uses the author's own feed,
`jack-clark.net`. VentureBeat was dropped. A second run (52972797357) had no errors in
any of the 22 remaining sources, including the new Import AI feed.

**Done when:** at least 80% of the sources that work locally also work on the runner,
including arXiv. **If not:** stop and reconsider a VPS, or Task Scheduler on the laptop.

### Session 2: Backend state and export

- [x] `collector.py`: reject links that are not `http`/`https`.
- [x] `pipeline.py`: add `--if-missing`.
- [x] `app/state.py`: `prune` and `check`. `check` runs SQLite's integrity check, requires
      today's edition to be complete with more than 0 stories, and requires every
      edition in the previously saved DB to still be there. (Comparing totals would miss losing
      an old edition on the day a new one is added.) Also fails if reading history is present.
- [x] `app/export.py`: write the JSON files. Move the row-to-model helpers out of `api.py`
      so both can use them until Session 6.

**Tests** (integration, using a real temporary SQLite file, because the risk is in the SQL):
- Prune removes reading state and old unprinted articles, and keeps every printed article.
- Check fails on a corrupt file, a 0-story edition, and a DB with fewer editions.
- Export matches the current API output for the same DB; unfinished editions are left out;
  an empty DB gives an empty list.
- `--if-missing` makes no API call when today's edition is complete, and does run when it
  is `failed`.

Unit tests: the URL check, including `javascript:`, `data:` and mixed case.

**Done when:** tests pass and exporting a *copy* of your real `news.db` gives 3 editions.

**Result, 2026-12-31: passed.** 74 tests; 3 editions exported from a copy, identical before and
after `prune`, which took the DB from 954 KB to 754 KB. The FastAPI output did not change.
`prune` keeps old undated and future-dated articles, because the lookback would not stop
those from returning as new.

### Session 3: Static frontend

- [x] `api.ts`: fetch the JSON files (`app.export` writes them to `frontend/public/data`,
      which Vite serves and copies into `dist/`). `vite.config.ts`: `base: "./"`, port 3000, no proxy.
- [x] `HashRouter`; `noindex` tag; Content-Security-Policy tag allowing only our own files.
- [x] `readingState.ts`: read marks and bookmarks, **keyed by article URL**, since DB ids could
      be reused if the DB were ever rebuilt. Each bookmark stores the whole story so the page
      needs no lookup.
- [x] Export/Import on the Bookmarks page. Import validates the file, including URL schemes,
      and rejects bad input with a visible message.
- [x] Browser search without `dangerouslySetInnerHTML`.
- [x] Remove `GenerateButton`; update the empty-state text.
- [x] `start.sh`: export, build and serve locally on port 3000.

**Tests** (add `vitest`; unit, because these are pure functions): search with several words,
no match, and `<script>` in a headline; import with bad JSON, wrong shape and a `javascript:`
URL; storage that is full or disabled.

**Done when:** every page works locally, including refresh on Archive, with FastAPI stopped.
Tag the last commit before this session `local-app` as the way back.

**Result, 2026-12-31: passed.** 37 frontend and 74 backend tests. The built site was also
driven in Edge, at `/` and under `/ai-news-agent/`: every page, refresh, export and import,
blocked and full storage, a hostile headline, and the CSP. It made no request outside its own
files. Choices the plan did not settle:
- Search matches the *start* of words, so `ai` does not find "said". It shows the newest 50.
- Import merges with what is there, so it cannot delete a bookmark.
- The CSP is added at build time only, because Vite's dev server needs an inline script.
- The 6 read marks in the local `news.db` were not carried over; there were no bookmarks.

### Session 4: Go public and publish

Order matters: scan, then public, then secret.

- [x] Run `gitleaks` over the full history. Any hit: stop and revoke that key first.
      *2026-12-31: 13 commits, no leaks. It does flag the key in the ignored `backend/.env`,
      so the scan works.*
- [x] You: **remove your Gmail address from history** (decided 2026-12-31). GitHub's "keep my email
      private" setting does not change existing commits; the address is stored inside them. So:
      commit, rewrite the emails with `git filter-branch`, and push to a **new** repo. The old one
      is renamed and stays private, because a force-push would leave the old commits readable by
      SHA. Rehearsed on a clone: only emails and commit ids change.
- [x] Write `scripts/save_state.sh` and `publish.yml`:
  - Triggers: the two schedules, manual, and push to `main` (rebuilds the site, no API call).
    No pull-request trigger, so outside code never runs near the key.
  - On push, skip prune, check and save as well as the pipeline. `check` requires today's
    edition, so a push before the morning run would otherwise fail.
  - Keep the restored DB as `previous.db`, because `check` needs `--previous`.
  - `concurrency` group without cancelling, so two runs never write the DB at once.
  - Permissions per job: build gets `contents: write`; deploy gets only `pages: write` and
    `id-token: write`.
  - Actions pinned to full commit SHAs, because tags can be moved to malicious code.
  - The write token exists only in the save step, and npm install scripts are off, so
    dependencies get fewer chances to misuse it.
- [x] You: run the script's push tests before that commit. In the new repo, push only the commit
      before `publish.yml` for now, so `main` exists but nothing runs yet.
- [x] You: make the repo public; turn on secret scanning and push protection; set Pages source
      to "GitHub Actions".
- [x] You: create the Anthropic workspace, spend limit and key; create the `news` environment
      limited to `main`; add the secret.
- [x] You: seed the `data` branch with a pruned **copy** of `news.db`.
- [x] You: push `main`. That run rebuilds the site without an API call, so it tests restore,
      build and deploy for free. It comes last because it needs everything above.
- [x] Run it manually. This one calls the API.

**Done when:** the site shows a new edition with the laptop off, and the downloaded `data`
branch DB has an empty `article_state`.

**Result, 2026-12-31: passed.** The free push run took 48 s and the API run 6 min 35 s. The live
site shows 4 editions, the newest with 31 stories. The `data` branch has one commit, and its DB
has an empty `article_state`. All 14 commits on `main` use `noreply`.
**Found:** that edition cost about $0.215, not "a cent or two". Daily, that is about $6.50 a
month, over a $5 limit. About half of the 625 articles sent to Claude were the previous day's
rejects, because the pipeline's 48 h candidate window is longer than the day between runs.

**Follow-up, same day:** each article is now judged for one edition only (those collected since
the last complete edition), which should halve the cost. The schedule was removed: you start
each edition from the Actions tab. `--if-missing` still makes a second run that day free.

### Session 5: Prove it holds up

After about 7 editions.

- [ ] Review run times, API cost (expect about $0.11 an edition), and DB size against the estimates here.
- [ ] Start it twice in one day. Confirm the second run makes no API call.
- [ ] Break it on purpose: run with a bad key. Expect a failed run, an email, the old site still
      up, and the `data` branch unchanged. Restore the key.
- [ ] Practise a restore: download `news.db` from `data` and run locally from it.

**Done when:** at least 6 of 7 runs published an edition without help.

### Session 6: Clean-up

Use the `cleanup-session` skill with the table below.

- [ ] Delete FastAPI (`api.py`, `main.py`), its dependencies, and DB code only it used
      (search index, reading state).
- [ ] Update the README: architecture, fresh-clone setup, how to run by hand, how to restore.
- [ ] Work through the table; run all tests; confirm one more edition.

## 5. Failure guide

| Symptom | Look at | Likely fix |
|---|---|---|
| No new edition | Actions tab | Run the workflow manually |
| "Restore news.db" fails | Does the `data` branch exist? | Seed it again (Session 4) from the newest `news.db` you have |
| Pipeline step fails with 401 or a spend-limit error | Anthropic Console | Replace the key or raise the limit |
| `check` fails | Its message | The saved DB is untouched; fix and re-run |
| Published, but the page looks old | Hard refresh | Browser or Pages caching |
| Key leaked | Revoke it in the Console **first** | Then replace the secret and find the cause |

## 6. Resources to clean up

Add a row in the same session that creates something. "Keep" rows are needed while the site
is live; remove them if you retire it.

| Where | What | Session | How to remove |
|---|---|---|---|
| Repo | `feed-check.yml` (temporary) | 1 | Delete the file in Session 6 |
| Laptop | Exported JSON (`frontend/public/data`), `frontend/dist`, DB copies | 2-4 | Delete the folders |
| GitHub | Private repo `ai-news-agent-old` (has your Gmail address) | 4 | Settings > Delete, once the new site works |
| Laptop | Git refs under `refs/original/` (the commits before the rewrite) | 4 | `git for-each-ref --format='delete %(refname)' refs/original \| git update-ref --stdin` |
| Git | Tag `local-app` | 3 | `git push origin :local-app`, once you no longer want a way back |
| Anthropic Console | Workspace and API key (keep) | 4 | Revoke the key, archive the workspace |
| GitHub | `news` environment and secret (keep) | 4 | Settings > Environments > delete |
| GitHub | `data` branch (keep) | 4 | `git push origin --delete data` |
| GitHub | Pages site and workflow (keep) | 4 | Disable the workflow, then unpublish Pages |
| Anthropic Console | Old local key, if no longer used | 6 | Revoke it and delete `backend/.env` |

## 7. Assumptions to verify

| Assumption | Checked in |
|---|---|
| Feeds accept requests from GitHub's runners | Session 1: yes, after switching the Import AI feed |
| Eastern time is right | Session 4: yes, confirmed 2026-12-31. `America/New_York` follows daylight saving |
| Four batches normally finish well within the timeout | Session 5 |
