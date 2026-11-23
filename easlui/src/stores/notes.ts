import { defineStore } from 'pinia';
import { ref, computed } from 'vue';
import {
  easlwebApiNotesListNotes,
  easlwebApiNotesCreateNote,
} from '@/client/sdk.gen';
import type { CaseNoteOut, CaseNoteIn, ClientRef } from '@/client/types.gen';

interface DraftNote {
  id: string;
  payload: CaseNoteIn;
  createdAt: string;
  synced: boolean;
  error?: string;
}

const STORAGE_KEY = 'easl_note_drafts';

function loadDrafts(): DraftNote[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveDrafts(drafts: DraftNote[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(drafts));
}

export const useNoteStore = defineStore('notes', () => {
  const notes = ref<CaseNoteOut[]>([]);
  const drafts = ref<DraftNote[]>(loadDrafts());
  const loading = ref(false);
  const error = ref<string | null>(null);

  const allItems = computed(() => {
    const unsynced = drafts.value
      .filter((d: DraftNote) => !d.synced)
      .map((d: DraftNote) => ({
        id: d.id,
        project: d.payload.project_id ? { id: d.payload.project_id, name: 'Draft' } as CaseNoteOut['project'] : null,
        clients: (d.payload.client_ids ?? []).map((cid: number) => ({ id: cid, display_name: 'Draft' }) as ClientRef),
        author: { id: 0, username: 'You', full_name: 'You' } as CaseNoteOut['author'],
        task_record: null,
        timestamp: d.createdAt,
        category: d.payload.category,
        risk_level: d.payload.risk_level,
        content: d.payload.content,
        isDraft: true,
      }));
    return [...unsynced, ...notes.value.map((n: CaseNoteOut) => ({ ...n, isDraft: false }))];
  });

  async function fetchNotes(clientId?: number) {
    loading.value = true;
    error.value = null;
    try {
      const { data } = await easlwebApiNotesListNotes({
        query: { mine: true, limit: 50, client_id: clientId },
        throwOnError: true,
      });
      notes.value = data ?? [];
    } catch (e: any) {
      error.value = e.message || 'Failed to fetch notes';
    } finally {
      loading.value = false;
    }
  }

  async function submitNote(payload: CaseNoteIn, draftId?: string) {
    try {
      const { data } = await easlwebApiNotesCreateNote({
        body: payload,
        throwOnError: true,
      });
      if (data) notes.value.unshift(data);
      if (draftId) {
        drafts.value = drafts.value.filter((d: DraftNote) => d.id !== draftId);
        saveDrafts(drafts.value);
      }
      return data;
    } catch (e: any) {
      if (!draftId) {
        const newDraft: DraftNote = {
          id: `draft-note-${Date.now()}`,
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

  async function retryDrafts() {
    const unsynced = drafts.value.filter((d: DraftNote) => !d.synced);
    for (const draft of unsynced) {
      try {
        await submitNote(draft.payload, draft.id);
      } catch {
        // keep in queue
      }
    }
  }

  function removeDraft(draftId: string) {
    drafts.value = drafts.value.filter((d: DraftNote) => d.id !== draftId);
    saveDrafts(drafts.value);
  }

  return {
    notes,
    drafts,
    loading,
    error,
    allItems,
    fetchNotes,
    submitNote,
    retryDrafts,
    removeDraft,
  };
});
