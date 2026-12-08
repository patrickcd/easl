<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { easlwebApiNotesCreateNote, easlwebApiTasksListTasks } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import { useDetail } from '~/composables/useDetail'
import { formatDateTime, taskTypeLabel } from '~/lib/activity'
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

const form = reactive({
  projectId: null as number | null,
  taskRecordId: null as number | null,
})
const clientIds = ref<number[]>([])
const submitting = ref(false)
const submitError = ref('')

async function submit() {
  submitting.value = true
  submitError.value = ''
  try {
    const { data: note } = await easlwebApiNotesCreateNote<true>({
      // The header record anchors a permanent id; category and content are
      // composed in the editor (same as the Django setup stage).
      body: {
        project_id: form.projectId,
        client_ids: clientIds.value,
        task_record_id: form.taskRecordId,
        category: '',
        content: '',
      },
    })
    void router.push(`/notes/${note.sqid}/edit`)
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
  <el-page-header content="New Case Note" class="mb-4" @back="router.push('/')" />

  <el-text type="info">
    Set the context for your note. Content will be composed in the next step.
  </el-text>

  <el-card shadow="never" class="mt-4">
    <el-form label-position="top" :disabled="submitting" @submit.prevent="submit">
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
        <ClientPicker v-model="clientIds" />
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

      <el-alert
        v-if="submitError"
        type="error"
        :title="submitError"
        :closable="false"
        class="mb-4"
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
  </el-card>
</template>
