#!/usr/bin/env bash
# Автотесты: pytest (правила разбора, шаблоны, конвейер Авито -> CRM -> Telegram, очередь, API) и vitest (форматирование).
#   ./scripts/test.sh               всё
#   ./scripts/test.sh --backend     только pytest
# PostgreSQL: TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost/leadbridge_test ./scripts/test.sh
# (DATABASE_URL из .env тесты не трогают; Авито, Битрикс24 и Telegram в тестах подменяются - сеть не нужна)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r backend/requirements-dev.txt
(cd backend && ../.venv/bin/python -m pytest -q)
if [ "${1:-}" != "--backend" ]; then
  if command -v npm >/dev/null 2>&1; then
    (cd frontend && { [ -d node_modules ] || npm ci; } && npm test && npm run typecheck)
  else
    echo "Node.js не найден: тесты фронтенда пропущены"
  fi
fi
