<script setup lang="ts">
import type { FormInstance, FormRules } from 'element-plus'
import { ElMessage } from 'element-plus'
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiClientsGetClient, easlwebApiTasksCreateTask } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { INTERACTION_TYPES, SESSION_COUNTS, TASK_TYPES } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { useProjectsStore } from '~/stores/projects'

const route = useRoute('/tasks/new')
const router = useRouter()

// Project options come from the shared, session-cached store.
const projectsStore = useProjectsStore()
void projectsStore.fetchProjects()

const formRef = ref<FormInstance>()
const submitting = ref(false)
const submitError = ref('')

const form = reactive({
  projectId: null as number | null,
  clientIds: [] as number[],
  date: new Date() as Date | null,
  taskType: '',
  interactionType: '',
  sessionsTaken: '',
  details: '',
})

const rules: FormRules = {
  projectId: [{ required: true, message: 'Select a project', trigger: 'change' }],
  date: [{ required: true, message: 'Pick a date and time', trigger: 'change' }],
  taskType: [{ required: true, message: 'Select a task type', trigger: 'change' }],
  interactionType: [{ required: true, message: 'Select an interaction type', trigger: 'change' }],
}

// Preselection mirrors the Django create view's get_initial(): ?project_id=
// preselects the project, ?sqid= preselects a client. The client lookup must
// finish before ClientPicker mounts so it can seed the display name.
const clientPrefill = ref<Array<{ id: number, display_name: string }> | null>(null)

const projectIdParam = Number(route.query.project_id)
if (Number.isInteger(projectIdParam) && projectIdParam > 0)
  form.projectId = projectIdParam

const sqidParam = route.query.sqid
const clientSqid = (Array.isArray(sqidParam) ? sqidParam[0] : sqidParam) ?? ''

if (clientSqid) {
  easlwebApiClientsGetClient<true>({ path: { client_id: clientSqid } })
    .then(({ data }) => {
      clientPrefill.value = [{ id: data.id, display_name: data.display_name }]
      form.clientIds = [data.id]
    })
    .catch(() => {
      // Unknown client sqid: open the form unpreselected (Django ignores it too).
      clientPrefill.value = []
    })
}
else {
  clientPrefill.value = []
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
    const { data: task } = await easlwebApiTasksCreateTask<true>({
      body: {
        project_id: projectId,
        client_ids: form.clientIds,
        // Aware UTC timestamp — same as the mobile app posts to this endpoint.
        date: date.toISOString(),
        task_type: form.taskType,
        interaction_type: form.interactionType,
        details: form.details,
        sessions_taken: form.sessionsTaken || undefined,
      },
    })
    ElMessage.success('Task saved')
    void router.push(`/tasks/${task.sqid}`)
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
  <el-page-header class="mb-4" @back="router.push('/')">
    <template #content>
      <span class="inline-flex items-center gap-2">
        <AppIcon name="Timer" />
        Log Task
      </span>
    </template>
  </el-page-header>

  <el-form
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
      <ClientPicker
        v-if="clientPrefill"
        v-model="form.clientIds"
        :initial-clients="clientPrefill"
      />
      <el-skeleton v-else :rows="1" animated class="w-full" />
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
      <el-button class="form-actions__btn" :disabled="submitting" @click="router.push('/')">
        Cancel
      </el-button>
      <el-button
        class="form-actions__btn"
        type="primary"
        native-type="submit"
        :loading="submitting"
      >
        Save Task Record
      </el-button>
    </div>
  </el-form>
</template>

<style scoped>
/*
 * Mobile layout for the field form — this page replaces the standalone
 * mobile app for task logging, so it bends the "Element Plus defaults
 * only" styling rule by owner decision.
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
