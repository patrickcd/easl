<script setup lang="ts">
import type { FormInstance, FormRules, TabPaneName } from 'element-plus'
import { useDebounceFn } from '@vueuse/core'
import { storeToRefs } from 'pinia'
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiNotesGetNote, easlwebApiNotesUpdateNote, easlwebApiNotesUpdateNoteContent, easlwebApiTasksListTasks } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { useDetail } from '~/composables/useDetail'
import { formatDateTime, NOTE_CATEGORIES, taskTypeLabel } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { renderMarkdown } from '~/lib/markdown'
import { useProjectsStore } from '~/stores/projects'

const route = useRoute('/notes/[sqid]/edit')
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

const formRef = ref<FormInstance>()
const form = reactive({
  projectId: null as number | null,
  taskRecordId: null as number | null,
  category: '',
  content: '',
})
const clientIds = ref<number[]>([])
const initialClients = ref<Array<{ id: number, display_name: string }>>([])
const hydrated = ref(false)

// Snapshot of the note as loaded, to detect user-defined field changes
// (only Save persists those — auto-save covers the content only).
const initialForm = reactive({
  projectId: null as number | null,
  taskRecordId: null as number | null,
  category: '',
  clientIds: [] as number[],
})

// Auto-save state, declared before the hydration watch below.
const AUTO_SAVE_MS = 2000
const saveStatus = ref<'' | 'saving' | 'saved' | 'error'>('')
const lastSavedContent = ref('')

watch(note, (loaded) => {
  if (!loaded)
    return
  form.projectId = loaded.project?.id ?? null
  form.taskRecordId = loaded.task_record?.id ?? null
  form.category = loaded.category
  form.content = loaded.content
  lastSavedContent.value = loaded.content
  clientIds.value = (loaded.clients ?? []).map(client => client.id)
  initialClients.value = (loaded.clients ?? []).map(client => ({
    id: client.id,
    display_name: client.display_name,
  }))
  initialForm.projectId = form.projectId
  initialForm.taskRecordId = form.taskRecordId
  initialForm.category = form.category
  initialForm.clientIds = [...clientIds.value]
  hydrated.value = true
}, { once: true })

const rules: FormRules = {
  category: [{ required: true, message: 'Please choose a category', trigger: 'change' }],
  content: [{ required: true, message: 'Content is required', trigger: 'blur' }],
}

// --- Content persistence: debounced auto-save (as in the Django editor),
// plus an immediate flush when the user switches to the Preview tab. --------

let contentSaveInFlight = false

async function persistContent() {
  // A Preview-click flush may have beaten a pending debounce, or a save may
  // still be in flight — skip when there is nothing new to persist.
  if (contentSaveInFlight || form.content === lastSavedContent.value)
    return
  contentSaveInFlight = true
  saveStatus.value = 'saving'
  try {
    await easlwebApiNotesUpdateNoteContent<true>({
      path: { note_id: noteSqid },
      body: { content: form.content },
    })
    lastSavedContent.value = form.content
    saveStatus.value = 'saved'
    setTimeout(() => {
      if (saveStatus.value === 'saved')
        saveStatus.value = ''
    }, 3000)
  }
  catch {
    saveStatus.value = 'error'
  }
  finally {
    contentSaveInFlight = false
  }
}

const saveContent = useDebounceFn(persistContent, AUTO_SAVE_MS)

watch(() => form.content, (content) => {
  // Skip the hydration write and no-op edits.
  if (!hydrated.value || content === lastSavedContent.value)
    return
  void saveContent()
})

const previewContent = computed(() => renderMarkdown(form.content))

// Switching to Preview flushes unsaved content immediately, so the saved
// indicator is up to date before the user reads the preview.
function onTabChange(name: TabPaneName) {
  if (name === 'preview')
    void persistContent()
}

function sameIds(a: number[], b: number[]) {
  return a.length === b.length && b.every(id => a.includes(id))
}

// True while there are changes auto-save has not persisted yet: pending
// content edits, or user-defined field changes (which only Save persists).
const hasUnsavedChanges = computed(() =>
  form.content !== lastSavedContent.value
  || form.category !== initialForm.category
  || form.projectId !== initialForm.projectId
  || form.taskRecordId !== initialForm.taskRecordId
  || !sameIds(clientIds.value, initialForm.clientIds),
)

const saveStatusLabel = computed(() => {
  switch (saveStatus.value) {
    case 'saving':
      return 'Saving…'
    case 'saved':
      return 'Saved'
    case 'error':
      return '⚠️ Not Saved'
    default:
      return ''
  }
})

// --- Full save -------------------------------------------------------------

const submitting = ref(false)
const submitError = ref('')

async function save() {
  if (!hasUnsavedChanges.value) {
    // Auto-save already persisted the current state — nothing to submit.
    void router.push(`/notes/${noteSqid}`)
    return
  }
  try {
    await formRef.value?.validate()
  }
  catch {
    return // validation failed; el-form shows the field errors
  }
  submitting.value = true
  submitError.value = ''
  try {
    await easlwebApiNotesUpdateNote<true>({
      path: { note_id: noteSqid },
      body: {
        project_id: form.projectId,
        client_ids: clientIds.value,
        task_record_id: form.taskRecordId,
        category: form.category,
        content: form.content,
      },
    })
    lastSavedContent.value = form.content
    void router.push(`/notes/${noteSqid}`)
  }
  catch (err) {
    submitError.value = extractErrorMessage(err)
  }
  finally {
    submitting.value = false
  }
}
</script>

<template>
  <el-page-header
    :content="`Update Case Note ${noteSqid}`"
    class="mb-4"
    @back="router.push(`/notes/${noteSqid}`)"
  />

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <el-form
    v-else-if="note"
    ref="formRef"
    label-position="top"
    :model="form"
    :rules="rules"
    :disabled="submitting"
    @submit.prevent="save"
  >
    <h3>Details</h3>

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
      <ClientPicker v-model="clientIds" :initial-clients="initialClients" />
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
      <el-tabs style="width: 100%" @tab-change="onTabChange">
        <el-tab-pane label="Edit" name="edit">
          <!-- Pale warm background makes the note text read as user-contributed -->
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="10"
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

    <div class="mb-4">
      <el-text
        size="small"
        :type="saveStatus === 'error' ? 'danger' : saveStatus === 'saved' ? 'success' : 'info'"
      >
        {{ saveStatusLabel }}
      </el-text>
    </div>

    <el-alert
      v-if="submitError"
      type="error"
      :title="submitError"
      :closable="false"
      class="mb-4"
    />

    <div class="flex justify-end gap-2">
      <el-button :disabled="submitting" @click="router.push(`/notes/${noteSqid}`)">
        Cancel
      </el-button>
      <el-button
        type="primary"
        native-type="submit"
        :loading="submitting"
        :disabled="!hasUnsavedChanges"
      >
        {{ hasUnsavedChanges ? 'Save Changes' : 'Saved' }}
      </el-button>
    </div>
  </el-form>
</template>
