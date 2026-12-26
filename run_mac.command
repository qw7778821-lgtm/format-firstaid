#!/usr/bin/env bash
# 本地开发启动器：用当前机器上的 Python + 项目内 .deps 驱动真实转换。
set -euo pipefail
cd "$(dirname "$0")"
PY="${FORMAT_FIRSTAID_PYTHON:-$(command -v python3)}"
export FORMAT_FIRSTAID_PYTHON="$PY"
export FORMAT_FIRSTAID_WORKER="$PWD/worker.py"
export FORMAT_FIRSTAID_WORKER_BIN=""
export FORMAT_FIRSTAID_PYTHONPATH="$PWD/.deps"
exec "$PWD/RadialFirstAid.app/Contents/MacOS/RadialFirstAid" "$@"
