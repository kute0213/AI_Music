#!/usr/bin/env bash
# 开发启动脚本：安装依赖（可选）、初始化数据库、启动唯一 Flask 服务。
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON_BIN="${PYTHON_BIN:-python3}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
DEBUG="${DEBUG:-1}"

if [ -f requirements.txt ] && [ "${SKIP_PIP:-0}" != "1" ]; then
  "$PYTHON_BIN" -m pip install -q -r requirements.txt
fi

"$PYTHON_BIN" scripts/init_db.py

export HOST="$HOST"
export PORT="$PORT"
export FLASK_DEBUG="$DEBUG"

echo "启动开发服务器：http://${HOST}:${PORT}"
exec "$PYTHON_BIN" app.py
