import { defineStore } from 'pinia';
import { ref } from 'vue';
import { easlwebApiProjectsListProjects } from '@/client/sdk.gen';
import type { ProjectOut } from '@/client/types.gen';

export const useProjectStore = defineStore('projects', () => {
  const projects = ref<ProjectOut[]>([]);
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function fetchProjects() {
    if (projects.value.length > 0 && !loading.value) return;
    loading.value = true;
    error.value = null;
    try {
      const { data } = await easlwebApiProjectsListProjects({ throwOnError: true });
      projects.value = data ?? [];
    } catch (e: any) {
      error.value = e.message || 'Failed to load projects';
    } finally {
      loading.value = false;
    }
  }

  return { projects, loading, error, fetchProjects };
});
