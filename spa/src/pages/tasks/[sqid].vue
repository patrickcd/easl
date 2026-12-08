<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiProjectsListProjects, easlwebApiTasksGetTask } from '~/client'
import { useDetail } from '~/composables/useDetail'
import {
  clientUrl,
  formatDateTime,
  interactionTypeLabel,
  projectUrl,
  sessionLabel,
  taskTypeLabel,
} from '~/lib/activity'

const route = useRoute('/tasks/[sqid]')
const router = useRouter()

const { data: task, loading, error } = useDetail(async () => {
  const result = await easlwebApiTasksGetTask<true>({
    path: { task_id: route.params.sqid },
  })
  return result.data
})

// Contract and lead practitioner live on the project record, not the task.
const { data: projects } = useDetail(async () =>
  (await easlwebApiProjectsListProjects<true>()).data,
)
const projectInfo = computed(() =>
  projects.value?.find(p => p.id === task.value?.project.id),
)
</script>

<template>
  <el-page-header content="Task Record" class="mb-4" @back="router.push('/')" />

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <template v-else-if="task">
    <el-card shadow="never" header="Task" class="mb-4">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="Recorded by">
          {{ task.staff.full_name }}, {{ formatDateTime(task.date) }}
        </el-descriptions-item>
        <el-descriptions-item label="Ref">
          {{ task.sqid }}
        </el-descriptions-item>
        <el-descriptions-item label="Type">
          <el-tag type="success" size="small">
            {{ taskTypeLabel(task.task_type) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="Interaction">
          {{ interactionTypeLabel(task.interaction_type) }}
        </el-descriptions-item>
        <el-descriptions-item v-if="task.sessions_taken" label="Sessions">
          {{ sessionLabel(task.sessions_taken) }}
        </el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card v-if="task.project" shadow="never" header="Project" class="mb-4">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="Project">
          <RouterLink :to="projectUrl(task.project.id)">
            {{ task.project.name }}
          </RouterLink>
        </el-descriptions-item>
        <el-descriptions-item label="Contract">
          {{ projectInfo?.contract_name ?? '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="Lead Practitioner">
          {{ projectInfo?.lead_practitioner?.full_name ?? '—' }}
        </el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card v-if="task.clients?.length" shadow="never" header="Client(s)" class="mb-4">
      <div v-for="client in task.clients ?? []" :key="client.id">
        <RouterLink :to="clientUrl(client.sqid)">
          {{ client.display_name }}
        </RouterLink>
      </div>
    </el-card>

    <el-card v-if="task.details" shadow="never" header="Details">
      <span class="whitespace-pre-wrap">{{ task.details }}</span>
    </el-card>
  </template>
</template>
