#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8000}"
PY="./.venv/bin/python"

# まず穏やかに止める
if lsof -ti tcp:"$PORT" >/dev/null 2>&1; then
  echo "[dev] stopping processes on port $PORT"
  lsof -ti tcp:"$PORT" | xargs kill || true
  sleep 0.5
fi

# まだ残ってたら強制
if lsof -ti tcp:"$PORT" >/dev/null 2>&1; then
  echo "[dev] force killing processes on port $PORT"
  lsof -ti tcp:"$PORT" | xargs kill -9 || true
fi

exec "$PY" -m uvicorn main:app --reload --port "$PORT"

cat > dev.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
PORT="${PORT:-8000}"
PY="./.venv/bin/python"
if lsof -ti tcp:"$PORT" >/dev/null 2>&1; then
  lsof -ti tcp:"$PORT" | xargs kill || true
  sleep 0.5
fi
if lsof -ti tcp:"$PORT" >/dev/null 2>&1; then
  lsof -ti tcp:"$PORT" | xargs kill -9 || true
fi
exec "$PY" -m uvicorn main:app --reload --port "$PORT"
SH
chmod +x dev.sh
