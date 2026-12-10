import type { UserOut } from '~/client'
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { easlwebApiMeMe } from '~/client'

/**
 * Cached profile of the signed-in user. App.vue needs it for the nav menu
 * and pages use it for author-only actions (e.g. editing task records), so
 * the request is made once per session and reused.
 */
export const useUserStore = defineStore('user', () => {
  const user = ref<UserOut | null>(null)
  const loading = ref(false)
  const loaded = ref(false)

  /**
   * Load the profile once; later calls are cache hits (no request) unless
   * `force` is set. A request already in flight is never duplicated, and
   * consumers bind reactively, so there is no need to await this.
   */
  async function fetchUser(force = false): Promise<void> {
    if (loading.value || (loaded.value && !force))
      return
    loading.value = true
    try {
      const result = await easlwebApiMeMe<true>()
      user.value = result.data
      loaded.value = true
    }
    catch {
      // Unauthenticated or backend unreachable (e.g. `pnpm dev` without
      // Django running): leave `loaded` false so a later visit retries.
      user.value = null
    }
    finally {
      loading.value = false
    }
  }

  return { user, loading, loaded, fetchUser }
})
