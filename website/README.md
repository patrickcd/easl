# EASL Backend

This directory contains the Django backend for the EASL Case Management Portal.

## Quick Start

```bash
cd website
source ../.venv/bin/activate
python manage.py migrate
python manage.py runserver
```

- Web app (SPA, site index): `http://localhost:8000/` — the built Vue app
  from `../spa/` (needs `pnpm build` in `../spa` first; see its README)
- Admin: `http://localhost:8000/easldb/`
- API docs: `http://localhost:8000/api/docs/`
- Field app (mobile SPA): `http://localhost:8000/field/`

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
- **Hidden IDs**: Primary keys are never exposed in URLs or the API. Each entity has a `sqid` (via `django-sqids`) — a short, URL-safe encoded string — used for public-facing routes and API parameters. This prevents enumeration attacks and hides database row counts.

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

**Web Views** (HTMX + UIKit — most pages have moved to the Vue SPA in `../spa/`,
which Django serves at `/` behind a catch-all; these trailing-slash pages remain):

| URL | View |
| :--- | :--- |
| `/` | Web SPA index (`../spa/` build) + catch-all for all SPA routes |
| `/tasks/` | My Tasks list (paginated) |
| `/task/new/` | Create task form (multi-client) |
| `/notes/` | My Case Notes list (paginated) |
| `/notes/new/` | Create case note form (multi-client, optional project, multi-file attachments) |
| `/attachments/{pk}/download/` | Download attachment (auth-gated) |
| `/easldb/` | Django Admin (inlines for client history) |

**Templates** live in `./easlweb/templates/easlweb/` (`base.html`, `casenote_list.html`, `casenote_form.html`, `taskrecord_list.html`, `taskrecord_form.html`, `login.html`).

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
| `STATICFILES_DIRS` | Includes `mobile/dist`/`mobile/dist/static` and `spa/dist/static` (built client apps) |
| `ALLOWED_HOSTS` | `easl.hauteluce.net`, `localhost` |

---

## Development Notes

### Adding new web views

Pattern: add `MyXxxView` in `website/easlweb/views.py` → wire URL in `website/easlweb/urls.py` → create template in `templates/easlweb/`. The existing views use `LoginRequiredMixin`, UIKit styling, and HTMX for dynamic partials.

### Adding API endpoints

Add a new router module in `website/easlweb/api/` (see `tasks.py` / `notes.py` for patterns), register it in `website/easlweb/api/__init__.py`, and update `openapi.json` for the SPA.

### File attachments

- Web form: `enctype="multipart/form-data"`, multi-file input, handled in `CaseNoteCreateView.form_valid()`
- `CaseNoteAttachment` has `external_id` / `external_url` / `storage_backend` fields ready for SharePoint migration
- Download protected by `attachment_download` view (author / staff only)
