# EASL Internal Dashboard

Vue 3 + Chart.js dashboard widget, built with Rsbuild.

## Stack

- **Vue 3** — component framework
- **Pinia** — reactive state management
- **Chart.js** — bar charts (4 charts matching the spec)
- **Vue Router** — client-side routing
- **Rsbuild** — bundler (fast dev server, production builds)
- **TypeScript** — type safety

## Directory Structure

```
dashboard/
├── src/
│   ├── components/
│   │   ├── Header.vue              # Sky-blue banner with EASL wordmark
│   │   ├── FilterBar.vue           # 8 dropdown filters + clear button
│   │   ├── KPICards.vue            # 5 summary cards (KPI row)
│   │   ├── BaseChart.vue           # Reusable Chart.js wrapper
│   │   ├── SessionsByContract.vue  # Middle row — left
│   │   ├── SessionsByClinician.vue # Middle row — center
│   │   ├── SessionsByTaskType.vue  # Middle row — right
│   │   ├── SessionsByProject.vue   # Bottom row — right
│   │   └── DataTable.vue           # Bottom row — left (expandable matrix)
│   ├── stores/
│   │   ├── filters.ts              # Shared filter state + query builder
│   │   └── data.ts                 # Chart data + table data (placeholder)
│   ├── views/
│   │   └── DashboardView.vue       # Main page, 5-row layout grid
│   ├── client/                     # Symlink → mobile/src/client (shared API client)
│   ├── App.vue
│   ├── index.ts                    # Entry point
│   ├── router/index.ts
│   └── index.css
├── public/
│   └── index.html
├── package.json
├── rsbuild.config.ts
└── tsconfig.json
```

## Scripts

```bash
npm install        # Install dependencies
npm run dev        # Start dev server (http://localhost:3000)
npm run build      # Type-check + production build → dist/
npm run preview    # Preview production build locally
npm run gen-api    # Regenerate API client from mobile/openapi.json
```

## Integration with Django

To embed the dashboard in a Django template:

1. Build: `npm run build`
2. Serve `dist/` from Django at a URL like `/dashboard/`
3. Wrap in a Django template with auth checks (the API calls use `credentials: 'include'`)

See `../website/easlweb/urls.py` and `../website/easlweb/views.py` for the existing SPA serving pattern to follow.

## Notes

- **Placeholder data**: All charts and tables currently use hard-coded sample data from the spec. Replace with API calls once endpoints are implemented in Django.
- **Filter → API wiring**: The `filters.ts` store builds query strings but doesn't yet call real endpoints. Wire up `fetchDashboardData()` to a new Django API endpoint.
- **Expandable rows**: The DataTable component has toggle state per row. When drill-down is implemented, expanded rows should fetch child projects via the API.
- **Chart.js**: Horizontal scrolling is handled naturally by the chart canvas sizing. No extra scrollbar logic needed.
