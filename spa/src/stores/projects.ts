import type { ProjectOut } from '~/client'
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { easlwebApiProjectsListProjects } from '~/client'
import { extractErrorMessage } from '~/lib/api'

/**
 * Cached list of projects visible to the current user. Several pages need
 * project metadata (contract, lead practitioner, filter options), so the
 * list is fetched once per session and reused until a reload is forced.
 */
export const useProjectsStore = defineStore('projects', () => {
  const projects = ref<ProjectOut[]>([])
  const loading = ref(false)
  const loaded = ref(false)
  const error = ref('')

  /**
   * Load the list once; later calls are cache hits (no request) unless
   * `force` is set. A request already in flight is never duplicated, and
   * consumers bind reactively, so there is no need to await this.
   */
  async function fetchProjects(force = false): Promise<void> {
    if (loading.value || (loaded.value && !force))
      return
    loading.value = true
    error.value = ''
    try {
      const result = await easlwebApiProjectsListProjects<true>()
      projects.value = result.data
      loaded.value = true
    }
    catch (err) {
      // Leave `loaded` false so a later visit retries.
      error.value = extractErrorMessage(err)
    }
    finally {
      loading.value = false
    }
  }

  function byId(id: number): ProjectOut | undefined {
    return projects.value.find(project => project.id === id)
  }

  return { projects, loading, loaded, error, fetchProjects, byId }
})
