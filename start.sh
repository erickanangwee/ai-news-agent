#!/usr/bin/env bash
# Start The AI Times at http://localhost:8010
# Usage: ./start.sh [--rebuild]   (--rebuild forces a fresh frontend build)
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f backend/.env ]; then
  echo "backend/.env not found — copy backend/.env.example and add your ANTHROPIC_API_KEY." >&2
  exit 1
fi

# Build the frontend if it hasn't been built yet (or on --rebuild)
if [ ! -d frontend/dist ] || [ "${1:-}" = "--rebuild" ]; then
  echo "Building frontend..."
  (cd frontend && npm install --no-fund --no-audit && npm run build)
fi

cd backend
uv sync
echo ""
echo "The AI Times -> http://localhost:8010"
exec uv run uvicorn app.main:app --port 8010 --reload
