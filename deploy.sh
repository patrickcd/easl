#!/bin/bash
# deploy.sh — CI-driven deploy for the easl demo VPS.
#
# Fetches the requested commit from GitHub into the serving repo
# (~/projects/easl), builds backend + clients, restarts gunicorn.
# Invoked by the GitHub Actions deploy job; can also be run by hand:
#
#   ./deploy.sh            # deploy github/main HEAD
#   ./deploy.sh <git-sha>  # deploy a specific commit
#
# Deployed commit = whatever ~/projects/easl 'main' is reset to.

set -euo pipefail

REPO_DIR="$HOME/projects/easl"
SHA="${1:-github/main}"

# keep a persistent log AND stream output back to the SSH session
exec > >(tee -a "$HOME/easl-deploy.log") 2>&1
echo "=== deploy $(date -Is) target=$SHA ==="

cd "$REPO_DIR"
git fetch github --prune --force
git reset --hard "$SHA"

# non-interactive SSH sessions have a minimal PATH: pin uv and node explicitly.
# No nvm/system node on this box; node comes from pi's managed installs.
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
NODE_BIN="$(find "$HOME/.local/share/pi-node" -maxdepth 2 -type d -name bin 2>/dev/null | sort -V | tail -1 || true)"
if [ -z "${NODE_BIN:-}" ]; then
  echo "!! node not found under ~/.local/share/pi-node — cannot build clients"
  exit 1
fi
export PATH="$NODE_BIN:$PATH"

echo "==> [1/6] Syncing Python dependencies"
uv sync --frozen

echo "==> [2/6] Migrations"
uv run python website/manage.py migrate --no-input

echo "==> [3/6] Syncing API clients (OpenAPI -> TS SDK)"
./sync-api.sh

echo "==> [4/6] Building mobile app"
(cd mobile && npm ci && npm run build)

echo "==> [5/6] Building web app (spa)"
# pnpm is pinned via packageManager; corepack ships with node and provides it.
(cd spa && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 corepack pnpm install --frozen-lockfile && corepack pnpm run build)

echo "==> [6/6] Collecting static files"
uv run python website/manage.py collectstatic --no-input

echo "==> Restarting gunicorn"
# sudoers: (root) NOPASSWD: /usr/bin/systemctl restart easlweb.service
sudo -n systemctl restart easlweb.service

echo "✅ deploy complete"
