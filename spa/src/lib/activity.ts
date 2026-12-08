import type { LocationQuery } from 'vue-router'

/**
 * Client-side copies of the Django model choice lists
 * (`easlweb.models.TaskRecord` / `CaseNote`). The API does not expose the
 * choice lists yet, so they are mirrored here — keep in sync when the
 * models change.
 */
export const TASK_TYPES = [
  { value: 'REFLECTIVE', label: 'Reflective Practice' },
  { value: 'OT_SUP', label: 'OT Supervision' },
  { value: 'TRAIN_DEL', label: 'Training Delivery' },
  { value: 'TRAIN_PREP', label: 'Training Preparation' },
  { value: 'POST_INC', label: 'Post Incident Support' },
  { value: 'OTHER', label: 'Other' },
] as const

export const INTERACTION_TYPES = [
  { value: 'F2F', label: 'Face to Face' },
  { value: 'TEL', label: 'Telephone' },
  { value: 'ONL', label: 'Online' },
] as const

export const NOTE_CATEGORIES = [
  { value: 'CLINICAL', label: 'Clinical / Psychiatric' },
  { value: 'HOUSING', label: 'Housing' },
  { value: 'GENERAL', label: 'General Social Care' },
] as const

/** Which records the feed shows: '' = tasks and notes. */
export type ActivityType = '' | 'task' | 'note'

/**
 * Activity feed filter state. The URL encoding mirrors the Django home
 * view's query params (q, type, mode, project, task_type, interaction_type,
 * note_category, date_from, date_to) so links and bookmarks survive the
 * switch from the server-rendered page to this SPA.
 */
export interface ActivityFilters {
  q: string
  type: ActivityType
  /** true = my activity (default); false = all staff activity. */
  mine: boolean
  project: number | null
  taskType: string
  interactionType: string
  noteCategory: string
  dateFrom: string
  dateTo: string
}

export const DEFAULT_ACTIVITY_FILTERS: ActivityFilters = {
  q: '',
  type: '',
  mine: true,
  project: null,
  taskType: '',
  interactionType: '',
  noteCategory: '',
  dateFrom: '',
  dateTo: '',
}

function firstValue(query: LocationQuery, name: string): string {
  const value = query[name]
  const first = Array.isArray(value) ? value[0] : value
  return typeof first === 'string' ? first : ''
}

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/

/** Parse URL query params (Django home encoding) into filter state. */
export function queryToFilters(query: LocationQuery): ActivityFilters {
  const type = firstValue(query, 'type')
  const project = firstValue(query, 'project')
  const dateFrom = firstValue(query, 'date_from')
  const dateTo = firstValue(query, 'date_to')
  return {
    q: firstValue(query, 'q'),
    type: type === 'task' || type === 'note' ? type : '',
    mine: firstValue(query, 'mode') !== 'all',
    project: /^\d+$/.test(project) ? Number(project) : null,
    taskType: firstValue(query, 'task_type'),
    interactionType: firstValue(query, 'interaction_type'),
    noteCategory: firstValue(query, 'note_category'),
    dateFrom: DATE_RE.test(dateFrom) ? dateFrom : '',
    dateTo: DATE_RE.test(dateTo) ? dateTo : '',
  }
}

/** Encode filter state back into the Django home query-string format. */
export function filtersToQuery(filters: ActivityFilters): Record<string, string> {
  const query: Record<string, string> = {}
  if (!filters.mine)
    query.mode = 'all'
  if (filters.q)
    query.q = filters.q
  if (filters.type)
    query.type = filters.type
  if (filters.project !== null)
    query.project = String(filters.project)
  // Type-conditional params are only sent for their own record type.
  if (filters.type === 'task') {
    if (filters.taskType)
      query.task_type = filters.taskType
    if (filters.interactionType)
      query.interaction_type = filters.interactionType
  }
  if (filters.type === 'note' && filters.noteCategory)
    query.note_category = filters.noteCategory
  if (filters.dateFrom)
    query.date_from = filters.dateFrom
  if (filters.dateTo)
    query.date_to = filters.dateTo
  return query
}

export function filtersEqual(a: ActivityFilters, b: ActivityFilters): boolean {
  return a.q === b.q
    && a.type === b.type
    && a.mine === b.mine
    && a.project === b.project
    && a.taskType === b.taskType
    && a.interactionType === b.interactionType
    && a.noteCategory === b.noteCategory
    && a.dateFrom === b.dateFrom
    && a.dateTo === b.dateTo
}

function anyFilterValue(query: LocationQuery): boolean {
  return ['project', 'task_type', 'interaction_type', 'note_category', 'date_from', 'date_to']
    .some(name => firstValue(query, name) !== '')
}

/**
 * Whether the collapsible filter section starts open — the Django home
 * view opens it when a type was chosen or any filter param is present.
 */
export function filterDetailsOpen(query: LocationQuery): boolean {
  return 'type' in query || anyFilterValue(query)
}

/**
 * Whether the search panel starts visible — Django opens it when a search
 * or filter is active, or when linked with an explicit `search` param.
 */
export function searchPanelOpen(query: LocationQuery): boolean {
  return filterDetailsOpen(query) || firstValue(query, 'q') !== '' || 'search' in query
}

// --- Display helpers -------------------------------------------------------

const timestampFormat = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})

/** "5 Mar 2025, 14:30" — same granularity as the Django feed template. */
export function formatActivityTimestamp(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : timestampFormat.format(date)
}

/** Django detail page for a task record or case note. */
export function activityDetailUrl(activity: { type: string, sqid: string }): string {
  return activity.type === 'task' ? `/tasks/${activity.sqid}/` : `/notes/${activity.sqid}/`
}

/** Django client profile page. */
export function clientUrl(sqid: string): string {
  return `/clients/${sqid}/`
}
