<script setup lang="ts">
import type { TaskRecordIn } from '~/client'
import { ElMessage } from 'element-plus'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiClientsGetClient, easlwebApiTasksCreateTask } from '~/client'
import TaskForm from '~/components/tasks/TaskForm.vue'

const route = useRoute('/tasks/new')
const router = useRouter()

// Preselection mirrors the Django create view's get_initial(): ?project_id=
// preselects the project, ?sqid= preselects a client. The client lookup must
// finish before ClientPicker mounts so it can seed the display name; until
// then TaskForm shows a skeleton in the client field.
const projectIdParam = Number(route.query.project_id)
const initialProjectId = Number.isInteger(projectIdParam) && projectIdParam > 0
  ? projectIdParam
  : null

const sqidParam = route.query.sqid
const clientSqid = (Array.isArray(sqidParam) ? sqidParam[0] : sqidParam) ?? ''

const clientPrefill = ref<Array<{ id: number, display_name: string }> | null>(null)

if (clientSqid) {
  easlwebApiClientsGetClient<true>({ path: { client_id: clientSqid } })
    .then(({ data }) => {
      clientPrefill.value = [{ id: data.id, display_name: data.display_name }]
    })
    .catch(() => {
      // Unknown client sqid: open the form unpreselected (Django ignores it too).
      clientPrefill.value = []
    })
}
else {
  clientPrefill.value = []
}

async function save(body: TaskRecordIn) {
  const { data: task } = await easlwebApiTasksCreateTask<true>({ body })
  ElMessage.success('Task saved')
  void router.push(`/tasks/ref/${task.sqid}`)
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

  <TaskForm
    :initial="{ projectId: initialProjectId, date: new Date() }"
    :clients="clientPrefill"
    submit-label="Save Task Record"
    :save="save"
    @cancel="router.push('/')"
  />
</template>
