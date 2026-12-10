# Proposal: SPA refresh on deploy (issue #15)

**Issue:** [#15 — SPA app upgrade triggers](https://github.com/patrickcd/easl-dev/issues/15)
**Status:** Implemented (branch `15-spa-app-upgrade-triggers`)
**Author:** Generated with pi, for review

---

## Problem

When a new version of the portal is deployed, users who already have the SPA
open in a browser tab keep running the **old** build until they happen to do a
full page refresh. Client-side navigation (Vue Router) and background API
calls (hey-api client) never reload the page, so a tab can stay stale for an
entire working session.

This is worse than a cosmetic issue: a deploy that changes the API surface
(renamed field, changed parameter) breaks the outdated client that is still
open. The OpenAPI → TypeScript sync workflow (`./sync-api.sh`) guarantees the
**new** SPA matches the **new** API — it says nothing about an **old** SPA
talking to a **new** API.

## Why it happens (current mechanics)

- `website/easlweb/views.py::serve_web_app` serves `spa/dist/index.html` for
  `/` and every unmatched path. The HTML is only fetched on a full page load.
- The built JS/CSS are content-hashed under `spa/dist/static/`, so those cache
  safely and forever — but nothing ever tells an already-running tab that a
  new build exists.
- The Django Ninja API declares a static `version="1.0.0"` that does not
  change per deploy, so it cannot serve as an upgrade signal.
- Related gap: `serve_web_app` returns the HTML with **no cache headers**, so
  browsers may heuristically cache `index.html` and a manual refresh can
  itself serve stale HTML.

## Goals

1. The backend advertises the version it is currently running.
2. The SPA detects, without a page reload, that the running backend no longer
   matches the build it was loaded from.
3. The user is prompted to refresh and is never force-reloaded mid-edit.
4. A full reload is guaranteed to fetch the new build (cache correctness).
5. Zero overhead in dev mode; no new heavy dependencies.

**Non-goals:** offline/PWA support, semantic API versioning or v1/v2 URL
namespacing, graceful degradation shims for old clients.

## Design

### 1. Version = deploy build id

The API and the SPA are built and deployed from the **same commit** (see
`deploy.sh`: fetch → migrate → `sync-api.sh` → `pnpm build` → collectstatic →
restart gunicorn). So a single build id — the deployed git SHA — identifies
both sides. No semver discipline is required.

`deploy.sh` writes the id before the build step:

```bash
echo "==> Recording build id"
git rev-parse --short=12 HEAD > .build-id
```

- **Django** reads `.build-id` (cached once per gunicorn worker start; a
  deploy restarts gunicorn, so the cache self-refreshes).
- **Vite** inlines it into the SPA at build time via `VITE_BUILD_ID`:

  ```bash
  # in deploy.sh, step [4/5]
  VITE_BUILD_ID="$(cat .build-id)" corepack pnpm --dir spa run build
  ```

  so `import.meta.env.VITE_BUILD_ID` is baked into the bundle. Absent file /
  `vite dev` → the SPA treats the value as `"dev"` and skips all checks.

### 2. Backend: version endpoint + response header

- `GET /api/version/` → `auth=None`, returns
  `{ "build_id": "a1b2c3d4e5f6", "api_version": "1.0.0" }`.
  Unauthenticated by design: it leaks nothing but a commit id, and lets an
  idle stale tab check even after its session would be questioned. Adding the
  endpoint requires the usual `./sync-api.sh` client regeneration.
- A small `AppVersionMiddleware` stamps `X-App-Version: <build_id>` on every
  `/api/` response (skip the docs/openapi paths). This gives **free,
  per-request freshness**: any API call the stale tab makes immediately
  reveals the mismatch — no extra network traffic.

### 3. SPA: detect + prompt

New module `spa/src/version.ts` (wired from `src/api.ts`, which already owns
the 401 interceptor):

- Record the baked `import.meta.env.VITE_BUILD_ID` at startup.
- Response interceptor: if `X-App-Version` is present, differs from the baked
  id, and neither value is `"dev"` → mark the app *outdated* (module-level
  flag / tiny Pinia store).
- Idle fallback: poll `GET /api/version/` every **5 minutes** (a low-cost
  catch for tabs with no API traffic, e.g. parked on a half-filled form).
  Polling pauses when `document.hidden`.
- UX: when outdated, show a non-blocking Element Plus alert banner above the
  app content:

  > **A new version of the portal is available.** Reload to get the latest
  > features and fixes. `[Reload now]` `[Dismiss]`

  - **Reload now** → `window.location.reload()` (full load, fresh HTML +
    hashed assets).
  - **Dismiss** → hides for the current session; the banner re-appears on the
    next route navigation so it can't be forgotten for days.
  - **Never auto-reload**: the user may be mid-form; forcing a reload could
    destroy unsaved work. (Optionally, a follow-up could auto-reload on route
    change — see Open questions.)
- The existing 401 → `/login/?next=…` redirect is already a full page
  navigation, so session expiry naturally picks up the newest build too.

### 4. Fix `index.html` caching

`serve_web_app` adds cache headers so a reload always revalidates the HTML
shell (hashed assets keep their immutable caching via WhiteNoise):

```python
response = HttpResponse(WEB_APP_INDEX.read_text(), content_type="text/html")
response["Cache-Control"] = "no-cache"   # revalidate; 304 when unchanged
```

Without this, the version check could work correctly but the reload itself
serve a browser-cached stale HTML.

## Alternatives considered

| Option | Verdict |
| :--- | :--- |
| **Poll `/api/version/` only** (no header) | Simpler, but detection latency up to one poll interval and periodic requests forever. The header piggybacks on traffic we already make; we keep the poll only as an idle fallback. |
| **Fetch own `/` and diff the script hash** | Fragile HTML parsing, and defeated by the very browser-caching bug it aims to fix. |
| **Service worker / `vite-plugin-pwa`** | Robust update flow, but heavy: SW lifecycle, update prompts, cache versioning — out of scope for an authenticated internal portal. |
| **Semver the OpenAPI spec and diff specs** | Requires release discipline for every deploy; doesn't help when only frontend assets changed (still want a refresh for consistency). Build id is objective and automatic. |

## Implementation plan

1. `deploy.sh` — write `.build-id`, export `VITE_BUILD_ID` for the SPA build.
2. `website/easlweb/middleware.py` — `AppVersionMiddleware` (+ register in
   `settings.MIDDLEWARE`), reading `.build-id` with per-worker caching.
3. `website/easlweb/api/version.py` — new router, mounted in `api/__init__.py`;
   run `./sync-api.sh` to regenerate the TS client.
4. `website/easlweb/views.py` — `Cache-Control: no-cache` on `serve_web_app`.
5. `spa/src/version.ts` + interceptor wiring in `spa/src/api.ts`; poll composable.
6. Banner component + mount point in `spa/src/App.vue`.
7. Vite: no config change needed if `VITE_BUILD_ID` is passed via env; add a
   `.env.development` with `VITE_BUILD_ID=dev` so dev builds always skip checks.

All changes are additive: old clients ignore `X-App-Version`, the endpoint is
new, and the first deploy of this feature carries matching API+SPA anyway.

## Testing

- **Backend** (`website/tests/`):
  - `/api/version/` returns the build id from `.build-id`; `"dev"` fallback
    when the file is absent.
  - `X-App-Version` present on API responses; `serve_web_app` emits
    `Cache-Control: no-cache`.
- **SPA**: unit-test the outdated-check as a pure function
  (`baked vs header vs "dev"`); CI (`pnpm lint && pnpm typecheck && pnpm build`)
  covers the rest.
- **Manual deploy test**: deploy, leave a tab open on the old build, deploy
  again → banner appears within one poll / next API call; Reload loads the new
  build; confirm no reload happens while a form has unsaved input.

## Decisions (resolved from the original open questions)

1. **Auto-reload on next route navigation: yes.** Once the server reports a
   newer build, the next in-app navigation hard-loads the target route
   (`router.beforeEach` → `window.location.assign(to.fullPath)`), so the new
   build takes over even if the banner was dismissed.
2. **Poll interval:** 5 minutes (skipped while the tab is hidden).
3. **Banner text:** does *not* display build ids — just "A new version of
   the portal is available".
