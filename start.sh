#!/usr/bin/env bash
# Start The AI Times at http://localhost:8010
# Usage: ./start.sh [--rebuild] [--port <n>]
#   --rebuild  force a fresh frontend build
#   --port     port for uvicorn (default 8010)
set -euo pipefail
cd "$(dirname "$0")"

REBUILD=0
PORT=8010
while [[ $# -gt 0 ]]; do
  case "$1" in
    --rebuild) REBUILD=1; shift ;;
    # "${2:-}" rather than "$2": under `set -u` a trailing bare `--port` would
    # otherwise abort with "unbound variable" instead of this message.
    --port)
      [[ "${2:-}" =~ ^[0-9]+$ ]] || { echo "error: --port needs a number" >&2; exit 1; }
      PORT="$2"; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 1 ;;
  esac
done

if [ ! -f backend/.env ]; then
  echo "backend/.env not found — copy backend/.env.example and add your ANTHROPIC_API_KEY." >&2
  exit 1
fi

# Build the frontend if it hasn't been built yet (or on --rebuild)
if [ ! -d frontend/dist ] || [ "$REBUILD" -eq 1 ]; then
  echo "Building frontend..."
  (cd frontend && npm install --no-fund --no-audit && npm run build)
fi

cd backend
uv sync
echo ""
echo "The AI Times -> http://localhost:$PORT"
exec uv run uvicorn app.main:app --port "$PORT" --reload
