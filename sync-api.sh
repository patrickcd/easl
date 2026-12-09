#!/usr/bin/env bash
set -euo pipefail

echo "🚀 Starting API synchronization..."

# 1. Generate the OpenAPI spec from Django (via uv, ensures env matches lockfile)
echo "📦 Generating OpenAPI spec from backend..."
cd website
uv run python manage.py export_openapi
uv run python -c "import json; json.load(open('openapi.json'))"  # sanity check
cd ..

# 2. Distribute the spec
echo "🚚 Distributing spec to spa..."
cp website/openapi.json spa/openapi.json

# 3. Regenerate SDKs — failures must abort the script
echo "🖥️ Regenerating SPA SDK..."
(cd spa && pnpm run api:sync)

echo "✅ API synchronization complete!"
