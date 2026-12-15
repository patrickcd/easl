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

- `Client` supports aliases, progressive identity confirmation, and duplicate merging (via the Django admin, see "Merging duplicate clients" below).
- `TaskRecord` → `clients` is **ManyToMany** (supports project-level tasks with zero, one, or many clients).
- `CaseNote` → `clients` is **ManyToMany** and links to an optional `Project` (supports project-wide notes with zero, one, or many clients).
- `CaseNote` has `CaseNoteAttachment` (separate model, future-proofed for SharePoint/Azure Blob).
- **Hidden IDs**: Primary keys are never exposed in URLs or the API. Each entity has a `sqid` (via `django-sqids`) — a short, URL-safe encoded string — used for public-facing routes and API parameters. This prevents enumeration attacks and hides database row counts.

**API** (Django Ninja, auto-generated OpenAPI — browse the full surface at
`/api/docs/`; regenerate the SPA client with `./sync-api.sh` after changes):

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
| `GET /api/case-notes/{sqid}/export/` | Download case note as a Word (.docx) document |
| `GET /api/contracts/{id}/report/?period_start=&period_end=` | Download contract monitoring report as a Word (.docx) document |

**Web views** — all pages live in the Vue SPA (`../spa/`), which Django serves
at `/` behind a login-required catch-all. Only these server-rendered concerns
remain:

| URL | Purpose |
| :--- | :--- |
| `/` | Web SPA index (`../spa/` build) + catch-all for all SPA routes |
| `/login/` / `/logout/` | Django session auth (login form) |
| `/attachments/{pk}/download/` | Download case note attachment (auth-gated) |
| `/easldb/` | Django Admin (inlines for client history; also where attachments are uploaded) |

**Templates** live in `./easlweb/templates/` — just `base.html` + `login.html`
(UKit styling) and the `404.html` / `500.html` error pages.

---

## Migrations & Database

The database backend is selected by `DATABASE_URL` in `website/.env`
(git-ignored; see `.env.example`). SQLite is the zero-config fallback when
no `.env` is present; Postgres is used for local dev and will back the
Azure App Service deployment. Local Postgres setup (role + db, and
`CREATEDB` so pytest-django can create its test database):

```sql
CREATE ROLE easl LOGIN PASSWORD '...' CREATEDB;
CREATE DATABASE easl_dev OWNER easl;
```

```ini
# website/.env
DATABASE_URL=postgres://easl:...@localhost:5432/easl_dev
```

Always use migrations:

```bash
python manage.py makemigrations easlweb
python manage.py migrate
```

Recent migrations:
- `0003_casenoteattachment.py` — added `CaseNoteAttachment` model
- `0004_clients_m2m_and_project.py` — `TaskRecord` & `CaseNote` `client` FK → `clients` M2M; added `CaseNote.project` FK
- `0005_fix_related_names.py` — state-only cleanup of related_names after M2M migration

---

## Roles & Permissions

`User.user_type` is the single authorisation knob; `is_staff` / `is_superuser`
are derived from it in `User.save()` — set the role, never the flags:

| Role | Django admin | Dashboard (SPA + API) | Read data | Create Task/Note | Update Tasks | Update Notes |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: |
| `MANAGEMENT` | ✓ | ✓ | all | ✓ | any | any |
| `STAFF` | ✗ | ✗ | all | ✓ | own only | any |
| `EXTERNAL` | ✗ | ✗ | assigned projects only | ✗ | ✗ | ✗ |

Enforced in the API via `User.is_management` / `User.has_staff_access`
(projects, notes, tasks, dashboard `ManagementAuth`, attachment download).
New users default to `STAFF`.

---

## Environment & Settings

Key `settings.py` entries:

| Setting | Value / Notes |
| :--- | :--- |
| `AUTH_USER_MODEL` | `easlweb.User` |
| `STATIC_URL` | `static/` |
| `MEDIA_URL` / `MEDIA_ROOT` | `media/` / `./media` (for attachments) |
| `STORAGES` | FileSystem default, Whitenoise for staticfiles |
| `STATICFILES_DIRS` | Includes `spa/dist/static` (built web app) |
| `ALLOWED_HOSTS` | `easl.hauteluce.net`, `localhost` |

---

## Development Notes

### Adding pages

New pages belong in the Vue SPA (`../spa/`, see its README) consuming the
Ninja API. Only server-side concerns (auth, admin, file downloads) stay in
Django: `views.py` holds just `attachment_download` and the `serve_web_app`
catch-all, wired in `urls.py`.

### Adding API endpoints

Add a new router module in `website/easlweb/api/` (see `tasks.py` / `notes.py` for patterns), register it in `website/easlweb/api/__init__.py`, and update `openapi.json` for the SPA.

### Merging duplicate clients

The admin (`/easldb/`) has a **"Merge selected clients"** action: select two or
more duplicate records in the client changelist, then on the intermediate page
pick which record survives and which value wins for every conflicting field
(non-blank values are pre-selected so data is never lost to a blank). On
confirm, all task records and case notes are re-linked to the surviving
record, the duplicates are deleted, and the merge is audited: the admin
history (`LogEntry`) of every record gets a human-readable merge narrative,
and django-auditlog entries are attributed to the acting user and tagged
with merge context in `additional_data` — one field-diff entry on the
surviving record and one delete entry per duplicate. The m2m link moves are
not logged per relationship (that would be one entry per transferred
task/note); their counts are part of the merge context instead. Merge
entries are flagged in the admin — a **Merge** column and event filter in
the audit log list (`/easldb/auditlog/logentry/`) and a badge + summary on
each client's audit history page. The logic lives in `easlweb/merging.py`
(`merge_clients` service + `ClientMergeForm`).

### File attachments

- Uploads currently happen via the Django admin (`/easldb/`); an API upload endpoint is TODO
- `CaseNoteAttachment` has `external_id` / `external_url` / `storage_backend` fields ready for SharePoint migration
- Download protected by the `attachment_download` view (author / staff only)
