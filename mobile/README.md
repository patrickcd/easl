# EASL Mobile App

Mobile-first field app for street / hostel workers. Built with Vue 3, Pinia, Vant 4 (mobile UI), and Rsbuild.

## Setup

Install the dependencies:

```bash
npm install
```

## Get started

Start the dev server, and the app will be available at [http://localhost:3000](http://localhost:3000).

```bash
npm run dev
```

Build the app for production:

```bash
npm run build
```

Preview the production build locally:

```bash
npm run preview
```

## Key Features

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

## Learn more

To learn more about Rsbuild, check out the following resources:

- [Rsbuild documentation](https://rsbuild.rs) - explore Rsbuild features and APIs.
- [Rsbuild GitHub repository](https://github.com/web-infra-dev/rsbuild) - your feedback and contributions are welcome!
