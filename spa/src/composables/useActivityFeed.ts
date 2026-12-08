import type { ActivityOut } from '~/client'
import type { ActivityFilters } from '~/lib/activity'
import { ref } from 'vue'
import { easlwebApiActivitiesListActivities } from '~/client'

/**
 * Feed page size. The API accepts 1–100; the Django home page rendered the
 * last 10 items, but this SPA feed is the primary listing so it shows more.
 */
const FEED_LIMIT = 50

function extractErrorMessage(err: unknown): string {
  if (typeof err === 'object' && err !== null && 'detail' in err) {
    const detail = (err as { detail?: unknown }).detail
    if (typeof detail === 'string')
      return detail
  }
  return 'Could not load the activity feed.'
}

/**
 * Merged task/note feed from /api/activities/ (newest first) with
 * de-duplication: only the most recent call may write results, so rapid
 * filter changes never interleave out-of-order responses.
 */
export function useActivityFeed() {
  const activities = ref<ActivityOut[]>([])
  const loading = ref(false)
  const error = ref('')

  let latestRequest = 0

  async function fetchActivities(filters: ActivityFilters): Promise<void> {
    const requestId = ++latestRequest
    loading.value = true
    error.value = ''

    const { data, error: apiError } = await easlwebApiActivitiesListActivities({
      query: {
        mine: filters.mine,
        limit: FEED_LIMIT,
        q: filters.q || undefined,
        type: filters.type || undefined,
        project_id: filters.project ?? undefined,
        // Type-conditional filters are only meaningful for their record type.
        task_type: filters.type === 'task' && filters.taskType ? filters.taskType : undefined,
        interaction_type: filters.type === 'task' && filters.interactionType ? filters.interactionType : undefined,
        note_category: filters.type === 'note' && filters.noteCategory ? filters.noteCategory : undefined,
        date_from: filters.dateFrom || undefined,
        date_to: filters.dateTo || undefined,
      },
    })

    if (requestId !== latestRequest)
      return

    if (apiError) {
      error.value = extractErrorMessage(apiError)
      activities.value = []
    }
    else {
      activities.value = data ?? []
    }
    loading.value = false
  }

  return { activities, loading, error, fetchActivities }
}
