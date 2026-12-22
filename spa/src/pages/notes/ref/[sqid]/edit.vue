<script setup lang="ts">
import type { FormRules } from 'element-plus'
import type { CaseNoteOut } from '~/client'
import { useDebounceFn, useTimeAgo } from '@vueuse/core'
import { ElMessage } from 'element-plus'
import { storeToRefs } from 'pinia'
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { easlwebApiNotesGetNote, easlwebApiNotesUpdateNote, easlwebApiNotesUpdateNoteContent, easlwebApiTasksListTasks } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import RichTextEditor from '~/components/ui/RichTextEditor.vue'
import { useDetail } from '~/composables/useDetail'
import { formatDateTime, taskTypeLabel } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { draftKeys, isServerNewer, useDraftsStore } from '~/stores/drafts'
import { useProjectsStore } from '~/stores/projects'
import { useUserStore } from '~/stores/user'

const route = useRoute('/notes/ref/[sqid]/edit')
const router = useRouter()
const noteSqid = route.params.sqid

/**
 * Local draft for this note (issue #75): mirrors every editable field so
 * typed input survives a crash, an offline period or a closed laptop.
 * `baseUpdated` is the note's last-updated timestamp as of the most recent
 * acknowledged server state — the base the #68 conflict policy compares
 * against on restore.
 */
interface NoteEditDraft {
  content: string
  projectId: number | null
  clientId: number | null
  clientName: string | null
  taskRecordId: number | null
  baseUpdated: string | null
}

const drafts = useDraftsStore()
const draftKey = draftKeys.noteEdit(noteSqid)
const restoredAt = ref<string | null>(null)
const baseUpdated = ref<string | null>(null)

// Project options come from the shared, session-cached store.
const projectsStore = useProjectsStore()
const { projects } = storeToRefs(projectsStore)
void projectsStore.fetchProjects()

// Linked task options: the user's own recent tasks, like the Django form.
const { data: myTasks, loading: tasksLoading } = useDetail(async () =>
  (await easlwebApiTasksListTasks<true>({ query: { mine: true, limit: 20 } })).data,
)

const userStore = useUserStore()
const { data: note, loading, error } = useDetail(async () => {
  // Bind the drafts store to the signed-in account before its first read
  // (same sequencing as the Write Up page): until the user is known,
  // persisted drafts may belong to a different user of this browser.
  await userStore.fetchUser()
  const result = await easlwebApiNotesGetNote<true>({
    path: { note_id: noteSqid },
  })
  return result.data
})

const form = reactive({
  projectId: null as number | null,
  taskRecordId: null as number | null,
  content: '',
})
// A note belongs to exactly one client (issue #62); the picker still
// speaks arrays, so the single selection is wrapped.
const clientIds = ref<number[]>([])
const clientNames = ref<Record<number, string>>({})
const initialClients = ref<Array<{ id: number, display_name: string }>>([])
const hydrated = ref(false)

const AUTO_SAVE_MS = 2000
const saveStatus = ref<'' | 'saving' | 'saved' | 'error'>('')
const lastSavedAt = ref(new Date())
const lastSavedAgo = useTimeAgo(lastSavedAt)

function snapshot() {
  return {
    project_id: form.projectId,
    task_record_id: form.taskRecordId,
    content: form.content,
    client_id: clientIds.value[0] ?? null,
  }
}

const lastSaved = ref<ReturnType<typeof snapshot> | null>(null)

watch(note, (loaded) => {
  if (!loaded)
    return
  form.projectId = loaded.project?.id ?? null
  form.taskRecordId = loaded.task_record?.id ?? null
  form.content = loaded.content
  const linked = loaded.client
  clientIds.value = linked ? [linked.id] : []
  clientNames.value = linked ? { [linked.id]: linked.display_name } : {}
  initialClients.value = linked ? [{ id: linked.id, display_name: linked.display_name }] : []
  baseUpdated.value = loaded.last_updated_at ?? loaded.timestamp
  lastSaved.value = snapshot()
  restoreDraft(loaded)
  hydrated.value = true
}, { once: true })

/**
 * Overlay a locally stored draft onto the freshly loaded note, if one
 * survives the #68 conflict policy: when the server record moved on since
 * the draft started, the draft is stale — discard it and keep the server
 * version (with a notice); otherwise adopt the draft (the auto-save watcher
 * then flushes it back to the server).
 */
function restoreDraft(loaded: CaseNoteOut) {
  const draft = drafts.read<NoteEditDraft>(draftKey)
  if (!draft)
    return
  if (isServerNewer(loaded.last_updated_at ?? loaded.timestamp, draft.data.baseUpdated)) {
    drafts.clear(draftKey)
    ElMessage.info('This note was updated elsewhere — its draft was discarded.')
    return
  }
  form.content = draft.data.content
  form.projectId = draft.data.projectId
  form.taskRecordId = draft.data.taskRecordId
  if (draft.data.clientId != null) {
    const name = draft.data.clientName ?? `Client #${draft.data.clientId}`
    clientIds.value = [draft.data.clientId]
    clientNames.value[draft.data.clientId] = name
    initialClients.value = [{ id: draft.data.clientId, display_name: name }]
  }
  else {
    clientIds.value = []
    initialClients.value = []
  }
  restoredAt.value = draft.savedAt
}

const rules: FormRules = {
  content: [{ required: true, message: 'Content is required', trigger: 'blur' }],
}

function sameDetails(a: ReturnType<typeof snapshot>, b: ReturnType<typeof snapshot>) {
  return a.project_id === b.project_id
    && a.task_record_id === b.task_record_id
    && a.client_id === b.client_id
}

const hasUnsavedChanges = computed(() => {
  const saved = lastSaved.value
  return !!saved && (form.content !== saved.content || !sameDetails(snapshot(), saved))
})
const saveError = ref('')
let saveInFlight: Promise<boolean> | null = null

/**
 * Mirror the current unsaved state into the drafts store — synchronously on
 * every edit, before the debounced auto-save: closing the laptop right
 * after typing must lose nothing. When nothing is unsaved the server
 * already holds everything, so the draft is dropped.
 */
function mirrorDraft() {
  if (!hasUnsavedChanges.value) {
    drafts.clear(draftKey)
    return
  }
  const clientId = clientIds.value[0] ?? null
  drafts.write<NoteEditDraft>(draftKey, {
    content: form.content,
    projectId: form.projectId,
    clientId,
    clientName: clientId != null ? clientNames.value[clientId] ?? null : null,
    taskRecordId: form.taskRecordId,
    baseUpdated: baseUpdated.value,
  })
}

function persistChanges(keepalive = false): Promise<boolean> {
  if (saveInFlight)
    return saveInFlight
  saveInFlight = (async () => {
    while (hasUnsavedChanges.value && lastSaved.value) {
      const current = snapshot()
      saveStatus.value = 'saving'
      saveError.value = ''
      try {
        const { data: saved } = sameDetails(current, lastSaved.value)
          ? await easlwebApiNotesUpdateNoteContent<true>({
              path: { note_id: noteSqid },
              body: { content: current.content },
              keepalive,
              throwOnError: true,
            })
          : await easlwebApiNotesUpdateNote<true>({
              path: { note_id: noteSqid },
              body: current,
              keepalive,
              throwOnError: true,
            })
        lastSaved.value = current
        // Advance the conflict base to what the server just acknowledged,
        // then refresh the mirror: dropped when everything reached the
        // server, re-written when edits landed mid-flight.
        baseUpdated.value = saved.last_updated_at ?? saved.timestamp
        lastSavedAt.value = new Date()
        saveStatus.value = 'saved'
        mirrorDraft()
      }
      catch (err) {
        saveStatus.value = 'error'
        saveError.value = extractErrorMessage(err)
        return false
      }
    }
    return true
  })().finally(() => {
    saveInFlight = null
  })
  return saveInFlight
}

const saveChanges = useDebounceFn(persistChanges, AUTO_SAVE_MS)

watch([() => form.projectId, () => form.taskRecordId, () => form.content, clientIds], () => {
  if (!hydrated.value)
    return
  mirrorDraft()
  if (hasUnsavedChanges.value)
    void saveChanges()
}, { deep: true })

// Read-only context shown above the editor: these fields identify the note
// and must stay visible even when the Details controls are collapsed.
// Computed from live form state so it reflects unsaved Project/Clients edits
// made in the Details section (picked clients are named via ClientPicker's
// `named` event, which also covers quick-created clients).
function onClientsNamed(clients: Array<{ id: number, display_name: string }>) {
  for (const client of clients)
    clientNames.value[client.id] = client.display_name
}

const contextClients = computed(() =>
  clientIds.value.map(id => clientNames.value[id] ?? `Client #${id}`).join(', ') || '—',
)
const contextProject = computed(() => {
  if (form.projectId == null)
    return '—'
  // The loaded note always names its own project; the store covers others.
  if (form.projectId === note.value?.project?.id)
    return note.value.project?.name ?? '—'
  return projects.value.find(project => project.id === form.projectId)?.name ?? '—'
})

onBeforeRouteLeave(async () => await persistChanges())

function onBeforeUnload(event: BeforeUnloadEvent) {
  if (hasUnsavedChanges.value || saveInFlight) {
    void persistChanges(true)
    event.preventDefault()
    event.returnValue = ''
  }
}

onMounted(() => window.addEventListener('beforeunload', onBeforeUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', onBeforeUnload))
</script>

<template>
  <el-page-header
    :content="`Update Case Note ${noteSqid}`"
    class="mb-4"
    @back="router.push(`/notes/ref/${noteSqid}`)"
  />

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <el-form
    v-else-if="note"
    label-position="top"
    :model="form"
    :rules="rules"
    @submit.prevent
  >
    <el-descriptions :column="2" border size="small" class="mb-4">
      <el-descriptions-item label="Project">
        {{ contextProject }}
      </el-descriptions-item>
      <el-descriptions-item label="Client">
        {{ contextClients }}
      </el-descriptions-item>
    </el-descriptions>

    <el-alert
      v-if="!drafts.isDurable"
      class="mb-4"
      type="warning"
      title="This browser is blocking local drafts (storage unavailable) — unsaved text will be lost if the page closes before it syncs."
      :closable="false"
    />
    <el-alert v-if="restoredAt" type="info" class="mb-4" :closable="true">
      <template #title>
        Draft restored from {{ formatDateTime(restoredAt) }}
      </template>
    </el-alert>

    <h3>Content</h3>

    <!-- WYSIWYG editor; stores markdown in the backend (issue #64). The pale
         warm background makes the note text read as user-contributed, as the
         textarea did before. -->
    <el-form-item prop="content">
      <RichTextEditor
        v-model="form.content"
        placeholder="Write your note…"
        :autofocus="note.content === ''"
        style="--ep-input-bg-color: var(--ep-color-warning-light-9)"
      />
    </el-form-item>

    <el-text v-if="saveStatus === 'saving'" size="small" type="info">
      Saving…
    </el-text>
    <el-text v-else-if="saveStatus === 'saved' && !hasUnsavedChanges" size="small" type="info">
      Last saved {{ lastSavedAgo }}
    </el-text>
    <el-alert
      v-if="saveStatus === 'error'"
      type="error"
      :title="`Could not save changes: ${saveError}`"
      :closable="false"
    />

    <el-collapse class="mt-4">
      <el-collapse-item name="details">
        <template #title>
          <h3 class="m-0">
            Details
          </h3>
        </template>

        <el-form-item label="Project">
          <el-select
            v-model="form.projectId"
            placeholder="No project"
            clearable
            filterable
            class="w-full"
          >
            <el-option
              v-for="project in projects"
              :key="project.id"
              :label="project.name"
              :value="project.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="Client">
          <ClientPicker
            v-model="clientIds"
            :multiple="false"
            :initial-clients="initialClients"
            @named="onClientsNamed"
          />
        </el-form-item>

        <el-form-item label="Linked Task">
          <el-select
            v-model="form.taskRecordId"
            placeholder="No linked task"
            clearable
            filterable
            :loading="tasksLoading"
            class="w-full"
          >
            <el-option
              v-for="task in myTasks ?? []"
              :key="task.id"
              :label="`${taskTypeLabel(task.task_type)} — ${formatDateTime(task.date)}`"
              :value="task.id"
            />
          </el-select>
        </el-form-item>
      </el-collapse-item>
    </el-collapse>
  </el-form>
</template>
