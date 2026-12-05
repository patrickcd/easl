import { defineStore } from 'pinia';
import { ref, computed } from 'vue';
import {
  easlwebApiTasksListTasks,
  easlwebApiTasksCreateTask,
  easlwebApiTasksUpdateTask,
} from '@/client/sdk.gen';
import type { TaskRecordOut, TaskRecordIn, ClientRef } from '@/client/types.gen';

interface DraftTask {
  id: string;
  payload: TaskRecordIn;
  createdAt: string;
  synced: boolean;
  error?: string;
}

const STORAGE_KEY = 'easl_task_drafts';

function loadDrafts(): DraftTask[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveDrafts(drafts: DraftTask[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(drafts));
}

export const useTaskStore = defineStore('tasks', () => {
  const tasks = ref<TaskRecordOut[]>([]);
  const drafts = ref<DraftTask[]>(loadDrafts());
  const loading = ref(false);
  const error = ref<string | null>(null);

  const allItems = computed(() => {
    const unsynced = drafts.value
      .filter((d: DraftTask) => !d.synced)
      .map((d: DraftTask) => ({
        ...d.payload,
        id: d.id as unknown as number,
        project: { id: d.payload.project_id, name: 'Draft' } as TaskRecordOut['project'],
        clients: (d.payload.client_ids ?? []).map((cid: number) => ({ id: cid, display_name: 'Draft' }) as ClientRef),
        staff: { id: 0, username: 'You', full_name: 'You' } as TaskRecordOut['staff'],
        target: d.payload.target_id ? ({ id: d.payload.target_id, name: 'Draft' } as TaskRecordOut['target']) : null,
        isDraft: true,
        date: d.payload.date,
      }));
    return [...unsynced, ...tasks.value.map((t: TaskRecordOut) => ({ ...t, isDraft: false }))];
  });

  async function fetchTasks(projectId?: number) {
    loading.value = true;
    error.value = null;
    try {
      const { data } = await easlwebApiTasksListTasks({
        query: { mine: true, limit: 50, project_id: projectId },
        throwOnError: true,
      });
      tasks.value = data ?? [];
    } catch (e: any) {
      error.value = e.message || 'Failed to fetch tasks';
    } finally {
      loading.value = false;
    }
  }

  async function submitTask(payload: TaskRecordIn, draftId?: string) {
    try {
      const { data } = await easlwebApiTasksCreateTask({
        body: payload,
        throwOnError: true,
      });
      if (data) tasks.value.unshift(data);
      if (draftId) {
        drafts.value = drafts.value.filter((d: DraftTask) => d.id !== draftId);
        saveDrafts(drafts.value);
      }
      return data;
    } catch (e: any) {
      if (!draftId) {
        const newDraft: DraftTask = {
          id: `draft-${Date.now()}`,
          payload,
          createdAt: new Date().toISOString(),
          synced: false,
          error: e.message,
        };
        drafts.value.push(newDraft);
        saveDrafts(drafts.value);
      }
      throw e;
    }
  }

  async function updateTask(taskId: number, payload: TaskRecordIn) {
    try {
      const { data } = await easlwebApiTasksUpdateTask({
        path: { task_id: taskId },
        body: payload,
        throwOnError: true,
      });
      if (data) {
        const idx = tasks.value.findIndex((t: TaskRecordOut) => t.id === taskId);
        if (idx >= 0) tasks.value[idx] = data;
      }
      return data;
    } catch (e: any) {
      throw e;
    }
  }

  async function retryDrafts() {
    const unsynced = drafts.value.filter((d: DraftTask) => !d.synced);
    for (const draft of unsynced) {
      try {
        await submitTask(draft.payload, draft.id);
      } catch {
        // keep in queue
      }
    }
  }

  function removeDraft(draftId: string) {
    drafts.value = drafts.value.filter((d: DraftTask) => d.id !== draftId);
    saveDrafts(drafts.value);
  }

  return {
    tasks,
    drafts,
    loading,
    error,
    allItems,
    fetchTasks,
    submitTask,
    updateTask,
    retryDrafts,
    removeDraft,
  };
});
