#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8010}"
FRONTEND_PORT="${FRONTEND_PORT:-5180}"

cleanup() {
  echo ""
  echo "Mnemo durduruluyor..."
  kill 0 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Backend (FastAPI :${BACKEND_PORT}) başlatılıyor..."
(
  cd "$ROOT_DIR/backend"
  .venv/bin/uvicorn main:app --host 127.0.0.1 --port "$BACKEND_PORT" --reload
) &

echo "Frontend (Vite :${FRONTEND_PORT}) başlatılıyor..."
(
  cd "$ROOT_DIR/frontend"
  VITE_BACKEND_PORT="$BACKEND_PORT" npm run dev -- --host 127.0.0.1 --port "$FRONTEND_PORT"
) &

echo ""
echo "Mnemo hazır: http://localhost:${FRONTEND_PORT}"
echo "Durdurmak için Ctrl+C basın."
wait
