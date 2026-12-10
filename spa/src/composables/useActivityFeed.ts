import type { MaybeRefOrGetter } from 'vue'
import type { ActivityOut } from '~/client'
import type { ActivityFilters } from '~/lib/activity'
import { ref, toValue } from 'vue'
import { easlwebApiActivitiesListActivities } from '~/client'
import { DEFAULT_ACTIVITY_FILTERS } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'

/**
 * Feed page size. The API accepts 1–100; the Django home page rendered the
 * last 10 items, but this SPA feed is the primary listing so it shows more.
 */
const FEED_LIMIT = 50

/**
 * Restricts a feed to a single entity, e.g. the recent-activity list on a
 * client or project detail page. All fields are optional.
 */
export interface ActivityFeedScope {
  /** Numeric client id (resolved from the client's sqid). */
  clientId?: number
  /** Numeric project id. */
  projectId?: number
  /** Numeric contract id — spans all of the contract's projects. */
  contractId?: number
  /** Page size override. */
  limit?: number
}

/**
 * Merged task/note feed from /api/activities/ (newest first) with
 * de-duplication: only the most recent call may write results, so rapid
 * filter changes never interleave out-of-order responses.
 */
export function useActivityFeed(scope?: MaybeRefOrGetter<ActivityFeedScope>) {
  const activities = ref<ActivityOut[]>([])
  const loading = ref(false)
  const error = ref('')

  let latestRequest = 0

  async function fetchActivities(filters: ActivityFilters = DEFAULT_ACTIVITY_FILTERS): Promise<void> {
    const requestId = ++latestRequest
    loading.value = true
    error.value = ''

    const feedScope = toValue(scope)

    const { data, error: apiError } = await easlwebApiActivitiesListActivities({
      query: {
        mine: filters.mine,
        limit: feedScope?.limit ?? FEED_LIMIT,
        q: filters.q || undefined,
        type: filters.type || undefined,
        project_id: filters.project ?? feedScope?.projectId ?? undefined,
        client_id: feedScope?.clientId ?? undefined,
        contract_id: feedScope?.contractId ?? undefined,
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
