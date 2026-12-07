# EASL Case Management Portal

**EASL** = Enabling Assessment Service London

A person-centric case management system for outreach workers, clinicians, and management. Replaces fragmented Word documents with a structured relational database while maintaining mobile-friendly offline-capable field data entry.

---

## Repo Layout

| Directory | Purpose |
| :--- | :--- |
| `./docs/` | Requirements & architecture docs |
| `./website/` | **Django backend** — models, API, web views, admin |
| `./dashboard/` | **Analytics Dashboard** — monitoring and KPI visualization |
| `./mobile/` | **Vue 3 mobile SPA** — field app built with Vant + Rsbuild |

---

## Project Components

### [Backend (`./website/`)](./website/README.md)
The core Django application providing the REST API via Django Ninja, managing the PostgreSQL/SQLite database, authentication, and administrative interfaces.

### [Dashboard (`./dashboard/`)](./dashboard/README.md)
An analytics interface used by management to monitor KPIs, contract matrices, and session trends across different boroughs and projects.

### [Mobile App (`./mobile/`)](./mobile/README.md)
A mobile-first Vue 3 Single Page Application designed for street and hostel workers. Features include offline support, quick task/note creation, and client search.

---

## Keeping Client and Server in Sync

In this project, the **Mobile App** and **Dashboard** are independent javascript programs running directly in the user's browser. Unlike traditional web applications where the server sends fully-formed HTML pages for a full page refresh, these apps communicate with the server through background network requests.

Because the server and the client are decoupled, any change to the server's data structure—such as renaming a database field or changing a parameter name—will cause the client apps to break unless they are informed of the change.

To prevent this, we use an automated synchronization workflow:

1.  **The Interface Specification (OpenAPI)**: We first generate a standardized, machine-readable description of the entire server interface using a format called **OpenAPI**. Think of this as a formal specification of every possible interaction between a client and the server.
2.  **Client Generation**: We then use this specification as a blueprint to automatically generate typed **TypeScript** code (a "client library"). The Mobile and Dashboard apps use this generated code to perform all communications.

(TypeScript is essentially Javascript + type annotations. It is converted back to regular javascript before being sent to the browser)

This ensures that the client applications always have a perfectly synchronized view of the server's interface. If the server changes, the client code is updated automatically, catching potential errors immediately during development. This is the crucial benefit - if the server code diverges from the javascript clients, the project will not build, and cannot be deployed in a broken state.

### Developer Command

Whenever you modify the backend API, run this command from the project root to refresh the clients:

```bash
./sync-api.sh
```

### Full Deployment Pipeline

After modifying the backend or syncing the API, you must rebuild the frontend assets and tell Django to collect them. The following sequence ensures the deployed files match the latest code:

1.  **Sync API**: `./sync-api.sh` (Updates TypeScript types from the OpenAPI spec).
2.  **Build Frontend**: 
    *   `cd mobile && npm run build`
    *   `cd dashboard && npm run build`
3.  **Collect Static Assets**: `cd website && python manage.py collectstatic`

This completes the chain: **Backend Logic** $\rightarrow$ **OpenAPI Spec** $\rightarrow$ **TypeScript Types** $\rightarrow$ **Compiled JS/CSS** $\rightarrow$ **Django Static Files**.

---

## High-Level Architecture

- **Data Model**: A person-centric model centered around `Clients`, linked to `TaskRecords` and `CaseNotes`. These encounters are contextualized within `Projects` and `Contracts`. Primary keys (`id`) are never exposed in URLs or the API — instead, each entity has a `sqid` (encoded via the `django-sqids` library) used for public-facing URLs and API parameters, keeping numeric IDs hidden.
- **API Layer**: The backend exposes an OpenAPI-compliant specification.
- **Consuming Clients**: Both the **Mobile App** and the **Dashboard** consume this API. The Mobile App uses an auto-generated TypeScript SDK to interact with the backend endpoints.

---

## Docs

- `./docs/proposal.md` — Original Power Apps proposal
- `./docs/gdpr.md` — Compliance comparison
- `./docs/scenarios.md` — Functional specs & BDD scenarios
- `./docs/django-app.md` — Django architecture notes
