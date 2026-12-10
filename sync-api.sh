#!/usr/bin/env bash
set -euo pipefail

# pnpm may be missing from PATH in non-interactive shells (e.g. the VPS
# deploy); fall back to corepack, which ships with node and installs the
# version pinned in spa/package.json's packageManager field.
if ! command -v pnpm >/dev/null 2>&1; then
  pnpm() { COREPACK_ENABLE_DOWNLOAD_PROMPT=0 corepack pnpm "$@"; }
  echo "ℹ️  pnpm not on PATH — using corepack shim"
fi

echo "🚀 Starting API synchronization..."

# 1. Generate the OpenAPI spec from Django (via uv, ensures env matches lockfile)
echo "📦 Generating OpenAPI spec from backend..."
cd website
uv run python manage.py export_openapi
uv run python -c "import json; json.load(open('openapi.json'))"  # sanity check
cd ..

# 2. Regenerate SDKs — failures must abort the script
#    (spa reads the canonical spec directly from website/openapi.json)
echo "🖥️ Regenerating SPA SDK..."
(cd spa && pnpm run api:sync)

echo "✅ API synchronization complete!"
