# EASL Case Management Portal

**EASL** = Enabling Assessment Service London

A person-centric case management system for outreach workers, clinicians, and management. Replaces fragmented Word documents with a structured relational database while maintaining mobile-friendly offline-capable field data entry.

---

## Repo Layout

| Directory | Purpose |
| :--- | :--- |
| `./docs/` | Requirements & architecture docs (proposal, GDPR analysis, BDD scenarios, Django design notes) |
| `./easlweb/` | **Django backend** — models, API, web views, admin |
| `./easlui/` | **Vue 3 mobile SPA** — field app built with Vant + Rsbuild |

---

## Quick Start

### Backend (`./easlweb/`)

```bash
cd easlweb
source ../.venv/bin/activate
python manage.py migrate
python manage.py runserver
```

- Web portal: `http://localhost:8000/`
- Admin: `http://localhost:8000/easldb/`
- API docs: `http://localhost:8000/api/docs/`
- Field app (SPA): `http://localhost:8000/field/`

### Frontend (`./easlui/`)

```bash
cd easlui
npm install
npm run dev      # http://localhost:3000
npm run build    # outputs to dist/ — served by Django at /field/
```

The SPA expects the API at the same origin (`credentials: 'include'`). In development it proxies via Rsbuild dev server; in production Django serves the built `dist/` files.

---

## Architecture Overview

### Backend (`easlweb` Django app)

**Auth**: Custom `User(AbstractUser)` with `INTERNAL_STAFF` / `EXTERNAL_CLINICIAN` types. On Azure, `EasyAuth` reads `X-MS-CLIENT-PRINCIPAL-NAME`; fallback to Django session auth for local dev.

**Data Model** (person-centric):

```
Contract → Project → Target        (funding / KPI context)
                ↕
              Client                (central persistent entity)
                ↕
    TaskRecord ↔ CaseNote         (encounters & narratives)
           ↑  ↕        ↑  ↕
       User (staff)  User (author)   (project FK on CaseNote)
```

- `Client` supports aliases, progressive identity confirmation, and duplicate merging (TODO).
- `TaskRecord` → `clients` is **ManyToMany** (supports project-level tasks with zero, one, or many clients).
- `CaseNote` → `clients` is **ManyToMany** and links to an optional `Project` (supports project-wide notes with zero, one, or many clients).
- `CaseNote` has `CaseNoteAttachment` (separate model, future-proofed for SharePoint/Azure Blob).

**API** (Django Ninja, auto-generated OpenAPI):

| Endpoint | Description |
| :--- | :--- |
| `GET /api/me/` | Current user |
| `GET /api/projects/` | List projects + targets |
| `GET /api/clients/?q=...` | Fuzzy client search |
| `GET /api/task-records/` | List tasks (query: `mine`, `limit`, `project_id`) |
| `POST /api/task-records/` | Create task (payload: `client_ids` array) |
| `PATCH /api/task-records/{id}/` | Update task (payload: `client_ids` array) |
| `GET /api/case-notes/` | List notes (query: `mine`, `limit`, `client_id`) |
| `POST /api/case-notes/` | Create note (`client_ids`, optional `project_id`) |
| `PATCH /api/case-notes/{id}/` | Update note (`client_ids`, `project_id`) |

**Web Views** (HTMX + UIKit, for desktop/laptop power users):

| URL | View |
| :--- | :--- |
| `/` | Home dashboard |
| `/tasks/` | My Tasks list (paginated) |
| `/task/new/` | Create task form (multi-client) |
| `/notes/` | My Case Notes list (paginated) |
| `/notes/new/` | Create case note form (multi-client, optional project, multi-file attachments) |
| `/attachments/{pk}/download/` | Download attachment (auth-gated) |
| `/easldb/` | Django Admin (inlines for client history) |

**Templates** live in `./easlweb/templates/easlweb/` (`base.html`, `casenote_list.html`, `casenote_form.html`, `taskrecord_list.html`, `taskrecord_form.html`, `home.html`, `login.html`).

### Frontend (`easlui` Vue SPA)

Mobile-first field app for street / hostel workers.

- **Stack**: Vue 3, Vue Router, Pinia, Vant 4 (mobile UI), Rsbuild (bundler), TypeScript
- **API client**: Auto-generated from `openapi.json` via `@hey-api/openapi-ts` → `./src/client/`
- **Offline support**: Drafts are saved to `localStorage` and retried on next app load

**Views** (`./src/views/`):

| Route | Component | Purpose |
| :--- | :--- | :--- |
| `/field/` | `HomeView.vue` | Quick actions + connection/draft status |
| `/field/tasks` | `TasksView.vue` | Pull-to-refresh list + FAB |
| `/field/tasks/new` | `TaskFormView.vue` | Create/edit task (project, multiple clients, date, type, etc.) |
| `/field/notes` | `NotesView.vue` | Pull-to-refresh list + detail dialog |
| `/field/notes/new` | `NoteFormView.vue` | Quick note (project, multiple clients, category, risk, content, linked task) |

**Stores** (`./src/stores/`):
- `auth.ts` — fetch current user
- `tasks.ts` — fetch/submit/update tasks, offline draft queue
- `notes.ts` — fetch/submit notes, offline draft queue
- `projects.ts` — fetch projects + targets

**Key SPA behaviours**:
- Tab bar: Home → App → Tasks → Notes
- Client search is debounced (≥2 chars) via `/api/clients/?q=...`
- Notes view has a "Longer notes & files → use web app" CTA (files not yet supported in SPA)
- Task edit pre-fills from store; draft edit pre-fills from `localStorage`

---

## Migrations & Database

SQLite in dev (litestream-backed in production). Always use migrations:

```bash
python manage.py makemigrations easlweb
python manage.py migrate
```

Recent migrations:
- `0003_casenoteattachment.py` — added `CaseNoteAttachment` model
- `0004_clients_m2m_and_project.py` — `TaskRecord` & `CaseNote` `client` FK → `clients` M2M; added `CaseNote.project` FK
- `0005_fix_related_names.py` — state-only cleanup of related_names after M2M migration

---

## Environment & Settings

Key `settings.py` entries:

| Setting | Value / Notes |
| :--- | :--- |
| `AUTH_USER_MODEL` | `easlweb.User` |
| `STATIC_URL` | `static/` |
| `MEDIA_URL` / `MEDIA_ROOT` | `media/` / `./media` (for attachments) |
| `STORAGES` | FileSystem default, Whitenoise for staticfiles |
| `STATICFILES_DIRS` | Includes `easlui/dist` and `easlui/dist/static` |
| `ALLOWED_HOSTS` | `easl.hauteluce.net`, `localhost` |

---

## Development Notes

### Regenerating the API client

If the Django Ninja API schema changes:

```bash
cd easlui
# The openapi.json is served at /api/openapi.json when dev server runs
# Copy it locally, then:
npx @hey-api/openapi-ts -i openapi.json -o src/client
```

### Adding new web views

Pattern: add `MyXxxView` in `easlweb/views.py` → wire URL in `easlweb/urls.py` → create template in `templates/easlweb/`. The existing views use `LoginRequiredMixin`, UIKit styling, and HTMX for dynamic partials.

### Adding API endpoints

Add a new router module in `easlweb/api/` (see `tasks.py` / `notes.py` for patterns), register it in `easlweb/api/__init__.py`, and update `openapi.json` for the SPA.

### File attachments

- Web form: `enctype="multipart/form-data"`, multi-file input, handled in `CaseNoteCreateView.form_valid()`
- `CaseNoteAttachment` has `external_id` / `external_url` / `storage_backend` fields ready for SharePoint migration
- Download protected by `attachment_download` view (author / staff only)

---

## Roadmap / Known TODOs

1. **SharePoint/Azure Blob attachment backend** — `CaseNoteAttachment` is model-ready; needs storage backend swap or bridge upload
2. **SPA attachment upload** — Note form currently shows "use web app" CTA; add file input + `FormData` POST
3. **Client duplicate merging** — UI and backend logic for reparenting records when two aliases resolve to one person
4. **DSAR export** — compliance data export per client
5. **Audit logging middleware** — Caldicott Principle 7 immutable access log
6. **Task edit in SPA** — route exists but may need polish for offline drafts
7. **Scheduled reports** — weekly activity summaries for commissioners

---

## Docs

- `./docs/proposal.md` — Original Power Apps proposal (superseded by Django implementation)
- `./docs/gdpr.md` — Compliance comparison: custom app vs Dataverse/SharePoint
- `./docs/scenarios.md` — Functional specs & BDD scenarios
- `./docs/django-app.md` — Django architecture notes (models, admin patterns, migrations)
