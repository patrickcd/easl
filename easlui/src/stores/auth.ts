import { defineStore } from 'pinia';
import { ref, computed } from 'vue';
import { easlwebApiMeMe } from '@/client/sdk.gen';
import type { UserOut } from '@/client/types.gen';

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserOut | null>(null);
  const loading = ref(false);
  const error = ref<string | null>(null);

  const isAuthenticated = computed(() => !!user.value);

  async function fetchMe() {
    loading.value = true;
    error.value = null;
    try {
      const { data } = await easlwebApiMeMe({ throwOnError: true });
      user.value = data ?? null;
    } catch (e: any) {
      error.value = e.message || 'Failed to fetch user';
      user.value = null;
    } finally {
      loading.value = false;
    }
  }

  return { user, loading, error, isAuthenticated, fetchMe };
});
