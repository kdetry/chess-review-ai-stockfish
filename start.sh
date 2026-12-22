#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

echo "Starting Chess Review Studio..."
echo "Backend:  http://localhost:8000"
echo "Frontend: http://localhost:5173"

# Start backend
(
  cd "$ROOT/backend"
  exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
) &
BE_PID=$!

# Start frontend
(
  cd "$ROOT/frontend"
  exec npm run dev
) &
FE_PID=$!

cleanup() {
  echo ""
  echo "Stopping servers..."
  kill "$BE_PID" "$FE_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

wait
