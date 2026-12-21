<script setup lang="ts">
import type { TaskRecordIn } from '~/client'
import { ElMessage } from 'element-plus'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiTasksGetTask, easlwebApiTasksUpdateTask } from '~/client'
import TaskForm from '~/components/tasks/TaskForm.vue'
import { useDetail } from '~/composables/useDetail'

const route = useRoute('/tasks/ref/[sqid]/edit')
const router = useRouter()
const taskSqid = route.params.sqid

const { data: task, loading, error } = useDetail(async () => {
  const result = await easlwebApiTasksGetTask<true>({
    path: { task_id: taskSqid },
  })
  return result.data
})

// Display names for the picker's preselected clients. TaskForm only mounts
// once the task has loaded (v-else-if below), so it seeds from these values.
const taskClients = computed(() =>
  (task.value?.clients ?? []).map(client => ({
    id: client.id,
    display_name: client.display_name,
  })),
)

async function save(body: TaskRecordIn) {
  await easlwebApiTasksUpdateTask<true>({ path: { task_id: taskSqid }, body })
  ElMessage.success('Task updated')
  void router.push(`/tasks/ref/${taskSqid}`)
}
</script>

<template>
  <el-page-header
    :content="`Update Task ${taskSqid}`"
    class="mb-4"
    @back="router.push(`/tasks/ref/${taskSqid}`)"
  />

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <TaskForm
    v-else-if="task"
    :initial="{
      projectId: task.project.id,
      date: new Date(task.date),
      taskType: task.task_type,
      interactionType: task.interaction_type,
      sessionsTaken: task.sessions_taken ?? '',
      details: task.details,
    }"
    :clients="taskClients"
    submit-label="Save Changes"
    :save="save"
    @cancel="router.push(`/tasks/ref/${taskSqid}`)"
  />
</template>
