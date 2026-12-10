<script setup lang="ts">
import type { FormInstance, FormRules } from 'element-plus'
import { ElMessage } from 'element-plus'
import { reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiTasksGetTask, easlwebApiTasksUpdateTask } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { useDetail } from '~/composables/useDetail'
import { INTERACTION_TYPES, SESSION_COUNTS, TASK_TYPES } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { useProjectsStore } from '~/stores/projects'

const route = useRoute('/tasks/[sqid]/edit')
const router = useRouter()
const taskSqid = route.params.sqid

// Project options come from the shared, session-cached store.
const projectsStore = useProjectsStore()
void projectsStore.fetchProjects()

const { data: task, loading, error } = useDetail(async () => {
  const result = await easlwebApiTasksGetTask<true>({
    path: { task_id: taskSqid },
  })
  return result.data
})

const formRef = ref<FormInstance>()
const submitting = ref(false)
const submitError = ref('')

const form = reactive({
  projectId: null as number | null,
  clientIds: [] as number[],
  date: null as Date | null,
  taskType: '',
  interactionType: '',
  sessionsTaken: '',
  details: '',
})

const initialClients = ref<Array<{ id: number, display_name: string }>>([])

// Hydrate the form once the task record arrives. The pre-flush watcher runs
// before the template re-renders, so `initialClients` is ready by the time
// ClientPicker mounts.
watch(task, (loaded) => {
  if (!loaded)
    return
  form.projectId = loaded.project.id
  form.clientIds = (loaded.clients ?? []).map(client => client.id)
  initialClients.value = (loaded.clients ?? []).map(client => ({
    id: client.id,
    display_name: client.display_name,
  }))
  form.date = new Date(loaded.date)
  form.taskType = loaded.task_type
  form.interactionType = loaded.interaction_type
  form.sessionsTaken = loaded.sessions_taken ?? ''
  form.details = loaded.details
}, { once: true })

const rules: FormRules = {
  projectId: [{ required: true, message: 'Select a project', trigger: 'change' }],
  date: [{ required: true, message: 'Pick a date and time', trigger: 'change' }],
  taskType: [{ required: true, message: 'Select a task type', trigger: 'change' }],
  interactionType: [{ required: true, message: 'Select an interaction type', trigger: 'change' }],
}

async function submit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (valid !== true)
    return
  const projectId = form.projectId
  const date = form.date
  if (projectId === null || date === null)
    return

  submitting.value = true
  submitError.value = ''
  try {
    await easlwebApiTasksUpdateTask<true>({
      path: { task_id: taskSqid },
      body: {
        project_id: projectId,
        client_ids: form.clientIds,
        // Aware UTC timestamp.
        date: date.toISOString(),
        task_type: form.taskType,
        interaction_type: form.interactionType,
        details: form.details,
        sessions_taken: form.sessionsTaken || undefined,
      },
    })
    ElMessage.success('Task updated')
    void router.push(`/tasks/${taskSqid}`)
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
    :content="`Update Task ${taskSqid}`"
    class="mb-4"
    @back="router.push(`/tasks/${taskSqid}`)"
  />

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <el-form
    v-else-if="task"
    ref="formRef"
    class="task-form"
    label-position="top"
    :model="form"
    :rules="rules"
    :disabled="submitting"
    @submit.prevent="submit"
  >
    <el-form-item label="Project" prop="projectId">
      <el-select
        v-model="form.projectId"
        placeholder="Select project"
        filterable
        class="w-full"
      >
        <el-option
          v-for="project in projectsStore.projects"
          :key="project.id"
          :label="project.name"
          :value="project.id"
        />
      </el-select>
    </el-form-item>

    <el-form-item label="Clients" prop="clientIds">
      <ClientPicker v-model="form.clientIds" :initial-clients="initialClients" />
    </el-form-item>

    <el-form-item label="Date" prop="date">
      <el-date-picker
        v-model="form.date"
        type="datetime"
        placeholder="Pick date and time"
        class="w-full"
      />
    </el-form-item>

    <el-form-item label="Task Type" prop="taskType">
      <el-select
        v-model="form.taskType"
        placeholder="Select task type"
        class="w-full"
      >
        <el-option
          v-for="taskType in TASK_TYPES"
          :key="taskType.value"
          :label="taskType.label"
          :value="taskType.value"
        />
      </el-select>
    </el-form-item>

    <el-form-item label="Interaction Type" prop="interactionType">
      <el-select
        v-model="form.interactionType"
        placeholder="Select interaction type"
        class="w-full"
      >
        <el-option
          v-for="interactionType in INTERACTION_TYPES"
          :key="interactionType.value"
          :label="interactionType.label"
          :value="interactionType.value"
        />
      </el-select>
    </el-form-item>

    <el-form-item label="Sessions Taken" prop="sessionsTaken">
      <el-select
        v-model="form.sessionsTaken"
        placeholder="Optional (legacy session count)"
        clearable
        class="w-full"
      >
        <el-option
          v-for="session in SESSION_COUNTS"
          :key="session.value"
          :label="session.label"
          :value="session.value"
        />
      </el-select>
    </el-form-item>

    <el-form-item label="Details" prop="details">
      <el-input
        v-model="form.details"
        type="textarea"
        :rows="4"
        placeholder="Optional details…"
      />
    </el-form-item>

    <el-alert
      v-if="submitError"
      type="error"
      :title="submitError"
      :closable="false"
      class="mb-4"
    />

    <div class="form-actions">
      <el-button class="form-actions__btn" :disabled="submitting" @click="router.push(`/tasks/${taskSqid}`)">
        Cancel
      </el-button>
      <el-button
        class="form-actions__btn"
        type="primary"
        native-type="submit"
        :loading="submitting"
      >
        Save Changes
      </el-button>
    </div>
  </el-form>
</template>

<style scoped>
/*
 * Mobile-friendly layout for the task form — same as the "new" form, this
 * page bends the "Element Plus defaults only" styling rule by owner decision.
 */

/* iOS Safari auto-zooms the viewport when an input with font-size < 16px
   is focused; EP controls are 14px by default. */
.task-form :deep(.ep-input__inner),
.task-form :deep(.ep-textarea__inner),
.task-form :deep(.ep-select__wrapper),
.task-form :deep(.ep-select__input) {
  font-size: 16px;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

@media (max-width: 767px) {
  /* The horizontal button pair overflows phone widths; stack instead,
     with the primary action at the bottom (thumb reach). */
  .form-actions {
    flex-direction: column;
  }

  .form-actions .form-actions__btn {
    width: 100%;
    margin-left: 0; /* EP adds margin-left between sibling buttons */
  }
}
</style>
