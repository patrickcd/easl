<script setup lang="ts">
import type { FormInstance, FormRules } from 'element-plus'
import type { TaskRecordIn } from '~/client'
import { reactive, ref, watch } from 'vue'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { INTERACTION_TYPES, SESSION_COUNTS, TASK_TYPES } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { useProjectsStore } from '~/stores/projects'

/**
 * Shared create/edit form for task records (used by /tasks/new and
 * /tasks/ref/[sqid]/edit). Owns the field state, validation, submit mechanics
 * and mobile-friendly styling; the embedding page supplies the initial
 * values, the preselected clients and the actual save (create vs update).
 */
const props = defineProps<{
  /** Submit button label. */
  submitLabel: string
  /** Persists the form payload; throw to surface the error inside the form. */
  save: (body: TaskRecordIn) => Promise<void>
  /** Seed values, read once on setup. */
  initial?: {
    projectId?: number | null
    date?: Date | null
    taskType?: string
    interactionType?: string
    sessionsTaken?: string
    details?: string
  }
  /**
   * Clients to preselect, with display names. Undefined/null while a
   * preselection lookup is still in flight — renders a skeleton instead
   * of the picker.
   */
  clients?: Array<{ id: number, display_name: string }> | null
}>()

const emit = defineEmits<{ cancel: [] }>()

// Project options come from the shared, session-cached store.
const projectsStore = useProjectsStore()
void projectsStore.fetchProjects()

const formRef = ref<FormInstance>()
const submitting = ref(false)
const submitError = ref('')

const form = reactive({
  projectId: props.initial?.projectId ?? null,
  clientIds: [] as number[],
  date: props.initial?.date ?? null,
  taskType: props.initial?.taskType ?? '',
  interactionType: props.initial?.interactionType ?? '',
  sessionsTaken: props.initial?.sessionsTaken ?? '',
  details: props.initial?.details ?? '',
})

// Client preselection can resolve after mount (the new-task page looks up a
// client sqid from the query string); sync the picker's ids when it arrives.
watch(
  () => props.clients,
  (clients) => {
    if (clients)
      form.clientIds = clients.map(client => client.id)
  },
  { immediate: true },
)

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
    await props.save({
      project_id: projectId,
      client_ids: form.clientIds,
      // Aware UTC timestamp.
      date: date.toISOString(),
      task_type: form.taskType,
      interaction_type: form.interactionType,
      details: form.details,
      sessions_taken: form.sessionsTaken || undefined,
    })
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
        v-if="clients"
        v-model="form.clientIds"
        :initial-clients="clients"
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
      <el-button class="form-actions__btn" :disabled="submitting" @click="emit('cancel')">
        Cancel
      </el-button>
      <el-button
        class="form-actions__btn"
        type="primary"
        native-type="submit"
        :loading="submitting"
      >
        {{ submitLabel }}
      </el-button>
    </div>
  </el-form>
</template>

<style scoped>
/*
 * Mobile-friendly layout for the task form — the task pages took over field
 * task logging when the standalone mobile app was retired, so they bend the
 * "Element Plus defaults only" styling rule by owner decision.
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
