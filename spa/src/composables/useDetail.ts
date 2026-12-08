import type { Ref, ShallowRef } from 'vue'
import { onMounted, ref, shallowRef } from 'vue'
import { extractErrorMessage } from '~/lib/api'

/**
 * Fetch-once helper for detail pages. `load` should call a generated SDK
 * function with `throwOnError` so failures reject. The loader runs on
 * mount; data, loading and error state are exposed reactively.
 */
export function useDetail<T>(load: () => Promise<T>): {
  data: ShallowRef<T | undefined>
  loading: Ref<boolean>
  error: Ref<string>
  reload: () => Promise<void>
} {
  const data = shallowRef<T>()
  const loading = ref(false)
  const error = ref('')

  async function reload(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      data.value = await load()
    }
    catch (err) {
      error.value = extractErrorMessage(err)
    }
    finally {
      loading.value = false
    }
  }

  onMounted(() => {
    void reload()
  })

  return { data, loading, error, reload }
}
