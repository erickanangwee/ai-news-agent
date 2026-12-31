#!/usr/bin/env bash
# Read The AI Times locally at http://localhost:3000
#
# What: exports news.db to JSON, builds the site, and serves the result.
# Why:  this is the same static build that GitHub Pages will host, so what works
#       here works there. It makes no API calls and needs no API key.
# Where: run by hand, from Git Bash. It needs a news.db, which
#        `uv run python -m app.pipeline` (in backend/) creates.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f backend/news.db ]; then
  echo "error: no backend/news.db yet. Print an edition first:" >&2
  echo "  cd backend && uv run python -m app.pipeline" >&2
  exit 1
fi

(cd backend && uv run python -m app.export)

cd frontend
npm install --no-fund --no-audit
npm run build

echo ""
echo "The AI Times -> http://localhost:3000  (Ctrl+C to stop)"
# node directly, not `npm run preview`: npm adds processes in between, and on
# Windows those can leave the server running after Ctrl+C.
exec node node_modules/vite/bin/vite.js preview
