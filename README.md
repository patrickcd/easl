# EASL Case Management Portal

**EASL** = Enabling Assessment Service London

A person-centric case management system for outreach workers, clinicians, and management. Replaces fragmented Word documents with a structured relational database while providing a mobile-friendly web interface for field data entry.

---

## Repo Layout

| Directory | Purpose |
| :--- | :--- |
| `./docs/` | Requirements & architecture docs |
| `./website/` | **Django backend** — models, API, auth, admin, file downloads |
| `./spa/` | **Vue 3 web SPA** — the portal's index page & monitoring dashboard (Element Plus + Vite) |

---

## Project Components

### [Backend (`./website/`)](./website/README.md)
The core Django application providing the REST API via Django Ninja, managing the PostgreSQL/SQLite database, authentication, and administrative interfaces. In production it also serves the built web SPA at `/` (a catch-all view hands every non-Django URL to the SPA's router).

### [Web App (`./spa/`)](./spa/README.md)
A Vue 3 + Element Plus single-page application serving the site's index page (activity stream) and the monitoring dashboard (KPIs, contract matrices, session trends) that used to live in the retired standalone `./dashboard/` app.

---

## Keeping Client and Server in Sync

In this project, the **Web App** is an independent javascript program running directly in the user's browser. Unlike traditional web applications where the server sends fully-formed HTML pages for a full page refresh, these apps communicate with the server through background network requests.

Because the server and the client are decoupled, any change to the server's data structure—such as renaming a database field or changing a parameter name—will cause the client apps to break unless they are informed of the change.

To prevent this, we use an automated synchronization workflow:

1.  **The Interface Specification (OpenAPI)**: We first generate a standardized, machine-readable description of the entire server interface using a format called **OpenAPI**. Think of this as a formal specification of every possible interaction between a client and the server.
2.  **Client Generation**: We then use this specification as a blueprint to automatically generate typed **TypeScript** code (a "client library"). The Web App uses this generated code to perform all communications.

(TypeScript is essentially Javascript + type annotations. It is converted back to regular javascript before being sent to the browser)

This ensures that the client application always has a perfectly synchronized view of the server's interface. If the server changes, the client code is updated automatically, catching potential errors immediately during development. This is the crucial benefit - if the server code diverges from the javascript client, the project will not build, and cannot be deployed in a broken state.

### Developer Command

Whenever you modify the backend API, run this command from the project root to refresh the clients:

```bash
./sync-api.sh
```

### CI & Deployment

Deployment to the demo VPS is automated via GitHub Actions (`.github/workflows/ci.yml`):

1.  **Pull requests** run CI: the Django test suite (`uv run pytest`), a backend static type check (`uv run ty check`), plus a type-checked production build of the web client.
2.  **Merges to `main`** additionally trigger the deploy job: the VPS runs `deploy.sh <sha>` over SSH, which checks out exactly the commit CI validated, then migrates, syncs the API client, builds the web app, collects static files, and restarts gunicorn. Build output is appended to `~/easl-deploy.log` on the VPS.
3.  **Branch protection**: `main` only accepts changes via pull requests with all status checks passing — direct and force pushes are rejected.

Setup on the VPS: a read/write **deploy key** lets the VPS fetch from GitHub, and the repo secrets `SSH_PRIVATE_KEY`, `SSH_KNOWN_HOSTS`, `SSH_HOST`, `SSH_USER` let Actions SSH in. Manual deploys remain possible (`ssh <vps> ~/projects/easl/deploy.sh`); migrating to Azure App Service later only swaps the deploy job.

### Database

The backend runs on whichever engine `DATABASE_URL` (in `website/.env`) points at — SQLite as the zero-config fallback, PostgreSQL otherwise (`psycopg` is a declared dependency). Preparing for Azure App Service: local dev runs against Postgres (see `website/README.md` for setup), and production will use Azure Database for PostgreSQL Flexible Server with `?sslmode=require` appended to the URL.

### Deploy versioning & SPA refresh trigger

Every deploy stamps itself with a **build id** — the deployed commit's SHA — so an already-open browser tab can tell it is out of date instead of silently talking to a changed backend (issue #15):

- `deploy.sh` writes the id to `.build-id` at the repo root (untracked) and exports it as `VITE_BUILD_ID` for the web app build.
- The backend stamps every `/api/` response with `X-App-Version` and also serves it from the unauthenticated `GET /api/version/` endpoint (`{"build_id": …, "api_version": …}`).
- The SPA bakes the id in at build time. Its API client checks every response's `X-App-Version` against the baked value, and a 5-minute poll of `/api/version/` covers tabs with no API traffic. On mismatch the app shows a "new version available" banner, and the next in-app navigation hard-loads the target route so the new build takes over. Local/dev builds (id `"dev"`) skip all checks.
- The SPA HTML shell is served with `Cache-Control: no-cache` so a reload always revalidates it; the content-hashed assets it references remain immutable.

Note: the deploy job executes `deploy.sh` as it already exists on the VPS — the *previously* deployed copy. Changes to `deploy.sh` therefore only take effect from the deploy *after* the one that merges them.

---

## BDD Contract Suite (Guardrails)

The system's key behavioural contracts — permission boundaries, ownership rules, audit trails — are defined as **executable Gherkin specifications**. These are deliberately guardrails, not an exhaustive functional description: scenarios pin the rules the system must enforce and stay small enough for humans to audit in full, while the implementation remains free to evolve behind them.

This is the backbone of safe human–LLM cooperation: an LLM-driven change is acceptable when it keeps the contract green, and the contract itself can be audited by reading the feature files and step definitions rather than the whole codebase.

- **Feature files** (the contract): `website/tests/features/*.feature`
- **Step definitions** (human-audited glue): `website/tests/step_defs/`
- Run with the normal suite: `uv run pytest` from `./website/`

Step definitions operate at the API boundary — WSGI requests in, JSON assertions out — and follow rules stated in `website/tests/step_defs/shared_steps.py`: `Given` steps may arrange state via the ORM; `When`/`Then` steps go through HTTP only and assert on JSON responses; public IDs (`sqid`s) are taken from API responses, never the database.

When the system gains a rule it must enforce, the rule starts as a scenario. If a change conflicts with an existing scenario, that is a contract conversation for a human — the scenario is not edited to fit the code.

---

## High-Level Architecture

- **Data Model**: A person-centric model centered around `Clients`, linked to `TaskRecords` and `CaseNotes`. These encounters are contextualized within `Projects` and `Contracts`. Primary keys (`id`) are never exposed in URLs or the API — instead, each entity has a `sqid` (encoded via the `django-sqids` library) used for public-facing URLs and API parameters, keeping numeric IDs hidden.
- **API Layer**: The backend exposes an OpenAPI-compliant specification.
- **Consuming Client**: The **Web App** consumes this API through an auto-generated TypeScript SDK.

---

## Docs

- `./docs/proposal.md` — Original Power Apps proposal
- `./docs/gdpr.md` — Compliance comparison
- `./docs/django-app.md` — Django architecture notes
- `./website/tests/features/` — executable BDD contract scenarios (see *BDD Contract Suite* above)
