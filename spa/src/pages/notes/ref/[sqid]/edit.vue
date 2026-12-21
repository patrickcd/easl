<script setup lang="ts">
import type { FormRules, TabPaneName } from 'element-plus'
import { useDebounceFn, useTimeAgo } from '@vueuse/core'
import { storeToRefs } from 'pinia'
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { easlwebApiNotesGetNote, easlwebApiNotesUpdateNote, easlwebApiNotesUpdateNoteContent, easlwebApiTasksListTasks } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { useDetail } from '~/composables/useDetail'
import { formatDateTime, NOTE_CATEGORIES, taskTypeLabel } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { renderMarkdown } from '~/lib/markdown'
import { useProjectsStore } from '~/stores/projects'

const route = useRoute('/notes/ref/[sqid]/edit')
const router = useRouter()
const noteSqid = route.params.sqid

// Project options come from the shared, session-cached store.
const projectsStore = useProjectsStore()
const { projects } = storeToRefs(projectsStore)
void projectsStore.fetchProjects()

// Linked task options: the user's own recent tasks, like the Django form.
const { data: myTasks, loading: tasksLoading } = useDetail(async () =>
  (await easlwebApiTasksListTasks<true>({ query: { mine: true, limit: 20 } })).data,
)

const { data: note, loading, error } = useDetail(async () => {
  const result = await easlwebApiNotesGetNote<true>({
    path: { note_id: noteSqid },
  })
  return result.data
})

const form = reactive({
  projectId: null as number | null,
  taskRecordId: null as number | null,
  category: '',
  content: '',
})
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
    category: form.category,
    content: form.content,
    client_ids: [...clientIds.value],
  }
}

const lastSaved = ref<ReturnType<typeof snapshot> | null>(null)

watch(note, (loaded) => {
  if (!loaded)
    return
  form.projectId = loaded.project?.id ?? null
  form.taskRecordId = loaded.task_record?.id ?? null
  form.category = loaded.category
  form.content = loaded.content
  clientIds.value = (loaded.clients ?? []).map(client => client.id)
  clientNames.value = Object.fromEntries(
    (loaded.clients ?? []).map(client => [client.id, client.display_name]),
  )
  initialClients.value = (loaded.clients ?? []).map(client => ({
    id: client.id,
    display_name: client.display_name,
  }))
  lastSaved.value = snapshot()
  hydrated.value = true
}, { once: true })

const rules: FormRules = {
  category: [{ required: true, message: 'Please choose a category', trigger: 'change' }],
  content: [{ required: true, message: 'Content is required', trigger: 'blur' }],
}

function sameIds(a: number[], b: number[]) {
  return a.length === b.length && b.every(id => a.includes(id))
}

function sameDetails(a: ReturnType<typeof snapshot>, b: ReturnType<typeof snapshot>) {
  return a.project_id === b.project_id
    && a.task_record_id === b.task_record_id
    && a.category === b.category
    && sameIds(a.client_ids, b.client_ids)
}

const hasUnsavedChanges = computed(() => {
  const saved = lastSaved.value
  return !!saved && (form.content !== saved.content || !sameDetails(snapshot(), saved))
})
const saveError = ref('')
let saveInFlight: Promise<boolean> | null = null

function persistChanges(keepalive = false): Promise<boolean> {
  if (saveInFlight)
    return saveInFlight
  saveInFlight = (async () => {
    while (hasUnsavedChanges.value && lastSaved.value) {
      const current = snapshot()
      saveStatus.value = 'saving'
      saveError.value = ''
      try {
        if (sameDetails(current, lastSaved.value)) {
          await easlwebApiNotesUpdateNoteContent<true>({
            path: { note_id: noteSqid },
            body: { content: current.content },
            keepalive,
            throwOnError: true,
          })
        }
        else {
          await easlwebApiNotesUpdateNote<true>({
            path: { note_id: noteSqid },
            body: current,
            keepalive,
            throwOnError: true,
          })
        }
        lastSaved.value = current
        lastSavedAt.value = new Date()
        saveStatus.value = 'saved'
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

watch([() => form.projectId, () => form.taskRecordId, () => form.category, () => form.content, clientIds], () => {
  if (hydrated.value && hasUnsavedChanges.value)
    void saveChanges()
}, { deep: true })

const previewContent = computed(() => renderMarkdown(form.content))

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

function onTabChange(name: TabPaneName) {
  if (name === 'preview')
    void persistChanges()
}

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
      <el-descriptions-item label="Clients">
        {{ contextClients }}
      </el-descriptions-item>
    </el-descriptions>

    <h3>
      Content
      <el-popover placement="right" width="360" trigger="click">
        <template #reference>
          <el-button link aria-label="Formatting tips" title="Formatting tips">
            <AppIcon name="QuestionFilled" />
          </el-button>
        </template>
        <p class="m-0">
          <strong>Writing tips</strong>
        </p>
        <p class="m-0">
          Notes support some simple formatting. Type:
        </p>
        <ul class="mb-1 mt-1 pl-4">
          <li><code># My heading</code> — a large heading</li>
          <li><code>## My section</code> — a smaller heading</li>
          <li><code>**important**</code> — <strong>important</strong></li>
          <li><code>*noted*</code> — <em>noted</em></li>
          <li><code>- point one</code> — bullet lists</li>
          <li><code>1. first</code> — numbered lists</li>
        </ul>
        <el-text size="small" type="info">
          Leave a blank line between paragraphs. Anything else is kept as
          plain text in the Word export.
        </el-text>
      </el-popover>
    </h3>

    <el-form-item prop="content">
      <el-tabs style="width: 100%" default-value="edit" @tab-change="onTabChange">
        <el-tab-pane label="Edit" name="edit">
          <!-- Pale warm background makes the note text read as user-contributed -->
          <el-input
            v-model="form.content"
            type="textarea"
            :autosize="{ minRows: 10, maxRows: 40 }"
            style="--ep-input-bg-color: var(--ep-color-warning-light-9)"
          />
        </el-tab-pane>
        <el-tab-pane label="Preview" name="preview">
          <!-- Content is sanitized markdown (see lib/markdown.ts). Rendered
               exactly like the detail page, warm background to match. -->
          <!-- eslint-disable vue/no-v-html -->
          <div
            v-if="previewContent"
            style="min-height: 14rem; padding: 0.5rem 1rem; border-radius: 4px; background-color: var(--ep-color-warning-light-9)"
            v-html="previewContent"
          />
          <!-- eslint-enable vue/no-v-html -->
          <el-text v-else type="info">
            (no content)
          </el-text>
        </el-tab-pane>
      </el-tabs>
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

        <el-form-item label="Clients">
          <ClientPicker
            v-model="clientIds"
            :initial-clients="initialClients"
            @named="onClientsNamed"
          />
        </el-form-item>

        <el-form-item label="Category" prop="category">
          <el-select v-model="form.category" class="w-full">
            <el-option
              v-for="category in NOTE_CATEGORIES"
              :key="category.value"
              :label="category.label"
              :value="category.value"
            />
          </el-select>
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
