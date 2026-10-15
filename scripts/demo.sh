#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
for dependency in uv git node npm; do
  command -v "$dependency" >/dev/null || { echo "Missing required dependency: $dependency" >&2; exit 1; }
done
uv sync --frozen --group integration
npm --prefix frontend ci
npm --prefix frontend run build
exec .venv/bin/python scripts/demo.py "$@"
