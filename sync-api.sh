#!/usr/bin/env bash

set -e

echo "🚀 Starting API synchronization..."

# 1. Generate the OpenAPI spec from Django
echo "📦 Generating OpenAPI spec from backend..."
cd website
../.venv/bin/python manage.py export_openapi
cd ..

# 2. Distribute the spec
echo "🚚 Distributing spec to mobile and dashboard..."
cp website/openapi.json mobile/openapi.json
cp website/openapi.json dashboard/openapi.json

# 3. Regenerate Mobile SDK
if [ -d "mobile" ]; then
    echo "📱 Regenerating Mobile SDK..."
    cd mobile
    npm run api:sync || echo "⚠️  Mobile api:sync failed or not implemented"
    cd ..
fi

# 4. Regenerate Dashboard SDK
if [ -d "dashboard" ]; then
    echo "📊 Regenerating Dashboard SDK..."
    cd dashboard
    npm run api:sync || echo "⚠️  Dashboard api:sync failed or not implemented"
    cd ..
fi

echo "✅ API synchronization complete!"
