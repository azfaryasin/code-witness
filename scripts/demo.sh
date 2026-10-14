#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
uv sync --frozen --group integration
npm --prefix frontend ci
npm --prefix frontend run build
exec .venv/bin/python scripts/demo.py "$@"
