<script setup lang="ts">
import type { FormInstance, FormRules } from 'element-plus'
import { storeToRefs } from 'pinia'
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { easlwebApiNotesCreateNote, easlwebApiTasksListTasks } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { useDetail } from '~/composables/useDetail'
import { formatDateTime, NOTE_CATEGORIES, taskTypeLabel } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { useProjectsStore } from '~/stores/projects'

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
  category: '',
})

const rules: FormRules = {
  category: [{ required: true, message: 'Please choose a category', trigger: 'change' }],
}
const clientIds = ref<number[]>([])
const submitting = ref(false)
const submitError = ref('')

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
        client_ids: clientIds.value,
        task_record_id: form.taskRecordId,
        category: form.category,
        content: '',
      },
    })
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

      <el-form-item label="Clients">
        <ClientPicker v-model="clientIds" />
      </el-form-item>

      <el-form-item label="Category" prop="category">
        <el-select v-model="form.category" placeholder="Choose a category">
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
