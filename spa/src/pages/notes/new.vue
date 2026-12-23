<script setup lang="ts">
import type { FormInstance, FormRules } from 'element-plus'
import { storeToRefs } from 'pinia'
import { reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { easlwebApiNotesCreateNote, easlwebApiTasksListTasks } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { useDetail } from '~/composables/useDetail'
import { formatDateTime, taskTypeLabel } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { draftKeys, useDraftsStore } from '~/stores/drafts'
import { useProjectsStore } from '~/stores/projects'
import { useUserStore } from '~/stores/user'

const router = useRouter()

// Project options come from the shared, session-cached store.
const projectsStore = useProjectsStore()
const { projects } = storeToRefs(projectsStore)
void projectsStore.fetchProjects()

// Linked task options: the user's own recent tasks, like the Django setup form.
const { data: myTasks, loading: tasksLoading } = useDetail(async () =>
  (await easlwebApiTasksListTasks<true>({ query: { mine: true, limit: 20 } })).data,
)

const formRef = ref<FormInstance>()
const form = reactive({
  projectId: null as number | null,
  taskRecordId: null as number | null,
})

const rules: FormRules = {}
// A note belongs to exactly one client (issue #62); the picker still
// speaks arrays, so the single selection is wrapped.
const clientIds = ref<number[]>([])
const clientNames = ref<Record<number, string>>({})
const initialClients = ref<Array<{ id: number, display_name: string }>>([])
const submitting = ref(false)
const submitError = ref('')

/**
 * New-record draft (issue #75): the header selections survive an abandoned
 * form and are always restored — no conflict handling, the record only
 * exists once "Continue to Editor" has succeeded.
 */
interface NoteNewDraft {
  projectId: number | null
  clientId: number | null
  clientName: string | null
  taskRecordId: number | null
}

const drafts = useDraftsStore()
const userStore = useUserStore()
const draftKey = draftKeys.noteNew()
const restoredAt = ref<string | null>(null)
/** Draft mirror stays off until the restore attempt has run, so it can
 * never clobber the stored draft with the still-empty form. */
const draftReady = ref(false)

function mirrorDraft() {
  const clientId = clientIds.value[0] ?? null
  if (form.projectId == null && clientId == null && form.taskRecordId == null) {
    drafts.clear(draftKey)
    return
  }
  drafts.write<NoteNewDraft>(draftKey, {
    projectId: form.projectId,
    clientId,
    clientName: clientId != null ? clientNames.value[clientId] ?? null : null,
    taskRecordId: form.taskRecordId,
  })
}

async function restoreDraft() {
  // Bind the drafts store to the signed-in account before its first read
  // (same sequencing as the Write Up page): until the user is known,
  // persisted drafts may belong to a different user of this browser.
  await userStore.fetchUser()
  const draft = drafts.read<NoteNewDraft>(draftKey)
  if (draft) {
    form.projectId = draft.data.projectId
    form.taskRecordId = draft.data.taskRecordId
    if (draft.data.clientId != null) {
      const name = draft.data.clientName ?? `Client #${draft.data.clientId}`
      clientIds.value = [draft.data.clientId]
      clientNames.value[draft.data.clientId] = name
      initialClients.value = [{ id: draft.data.clientId, display_name: name }]
    }
    restoredAt.value = draft.savedAt
  }
  draftReady.value = true
}

void restoreDraft()

watch([() => form.projectId, () => form.taskRecordId, clientIds], () => {
  if (draftReady.value)
    mirrorDraft()
}, { deep: true })

function onClientsNamed(clients: Array<{ id: number, display_name: string }>) {
  for (const client of clients)
    clientNames.value[client.id] = client.display_name
}

async function submit() {
  try {
    await formRef.value?.validate()
  }
  catch {
    return
  }
  submitting.value = true
  submitError.value = ''
  try {
    const { data: note } = await easlwebApiNotesCreateNote<true>({
      // The header record anchors a permanent id; content is composed in the
      // editor (same as the Django setup stage).
      body: {
        project_id: form.projectId,
        client_id: clientIds.value[0] ?? null,
        task_record_id: form.taskRecordId,
        content: '',
      },
    })
    // The record exists now — the draft's job is done.
    drafts.clear(draftKey)
    void router.push(`/notes/ref/${note.sqid}/edit`)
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
  <el-page-header @back="router.push('/')">
    <template #content>
      <span class="inline-flex items-center gap-2">
        <AppIcon name="Document" />
        New Case Note
      </span>
    </template>
  </el-page-header>

  <div style="margin-top: 2rem">
    <el-alert
      v-if="!drafts.isDurable"
      class="mb-4"
      type="warning"
      title="This browser is blocking local drafts (storage unavailable) — your selections will be lost if the page closes."
      :closable="false"
    />
    <el-alert v-if="restoredAt" class="mb-4" type="info" :closable="true">
      <template #title>
        Draft restored from {{ formatDateTime(restoredAt) }}
      </template>
    </el-alert>

    <el-form ref="formRef" :model="form" :rules="rules" label-position="left" size="large" label-width="auto" :disabled="submitting" @submit.prevent="submit">
      <el-form-item label="Project">
        <el-select
          v-model="form.projectId"
          placeholder="No project"
          clearable
          filterable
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
        >
          <el-option
            v-for="task in myTasks ?? []"
            :key="task.id"
            :label="`${taskTypeLabel(task.task_type)} — ${formatDateTime(task.date)}`"
            :value="task.id"
          />
        </el-select>
      </el-form-item>

      <el-alert
        v-if="submitError"
        type="error"
        :title="submitError"
        :closable="false"
      />

      <div class="flex justify-end gap-2">
        <el-button :disabled="submitting" @click="router.push('/')">
          Cancel
        </el-button>
        <el-button type="primary" native-type="submit" :loading="submitting">
          Continue to Editor
        </el-button>
      </div>
    </el-form>
  </div>
</template>
