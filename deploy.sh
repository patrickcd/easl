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
#
# NOTE: the CI deploy job executes this file as it already exists on the
# VPS — the *previously* deployed copy. Changes made here only take effect
# from the deploy after the one that merges them.

set -euo pipefail

REPO_DIR="$HOME/projects/easl"
SHA="${1:-github/main}"

# keep a persistent log AND stream output back to the SSH session
exec > >(tee -a "$HOME/easl-deploy.log") 2>&1
echo "=== deploy $(date -Is) target=$SHA ==="

cd "$REPO_DIR"
git fetch github --prune --force
git reset --hard "$SHA"

# Build id shared by the backend (X-App-Version header, /api/version/) and
# the SPA build (VITE_BUILD_ID) so stale SPA tabs can detect a new deploy
# and prompt the user to refresh (issue #15). Untracked; overwritten here
# on every deploy.
export VITE_BUILD_ID="$(git rev-parse --short=12 HEAD)"
echo "$VITE_BUILD_ID" > .build-id
echo "==> Build id: $VITE_BUILD_ID"

# non-interactive SSH sessions have a minimal PATH: pin uv, pnpm and node
# explicitly. No nvm/system node on this box; node comes from pi's managed
# installs, pnpm from the standalone installer.
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.local/share/pnpm/bin:$PATH"
NODE_BIN="$(find "$HOME/.local/share/pi-node" -maxdepth 2 -type d -name bin 2>/dev/null | sort -V | tail -1 || true)"
if [ -z "${NODE_BIN:-}" ]; then
  echo "!! node not found under ~/.local/share/pi-node — cannot build clients"
  exit 1
fi
export PATH="$NODE_BIN:$PATH"

echo "==> [1/5] Syncing Python dependencies"
uv sync --frozen

echo "==> [2/5] Migrations"
uv run python website/manage.py migrate --no-input

echo "==> [3/5] Syncing API clients (OpenAPI -> TS SDK)"
./sync-api.sh

echo "==> [4/5] Building web app (spa)"
# pnpm is pinned via packageManager; corepack ships with node and provides it.
(cd spa && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 corepack pnpm install --frozen-lockfile && corepack pnpm run build)

echo "==> [5/5] Collecting static files"
uv run python website/manage.py collectstatic --no-input

echo "==> Restarting gunicorn"
# sudoers: (root) NOPASSWD: /usr/bin/systemctl restart easlweb.service
sudo -n systemctl restart easlweb.service

echo "✅ deploy complete"
