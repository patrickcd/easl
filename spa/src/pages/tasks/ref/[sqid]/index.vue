<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiTasksGetTask } from '~/client'
import { useDetail } from '~/composables/useDetail'
import {
  clientUrl,
  formatDateTime,
  interactionTypeLabel,
  projectUrl,
  sessionLabel,
  taskTypeLabel,
} from '~/lib/activity'
import { useProjectsStore } from '~/stores/projects'
import { useUserStore } from '~/stores/user'

const route = useRoute('/tasks/ref/[sqid]/')
const router = useRouter()

const { data: task, loading, error } = useDetail(async () => {
  const result = await easlwebApiTasksGetTask<true>({
    path: { task_id: route.params.sqid },
  })
  return result.data
})

// Contract and lead practitioner live on the project record, not the task.
const projectsStore = useProjectsStore()
void projectsStore.fetchProjects()

// Only the author can edit a task record (the PATCH endpoint is
// author-restricted), so the Edit button is hidden for everyone else.
const userStore = useUserStore()
void userStore.fetchUser()
const canEdit = computed(() =>
  task.value !== undefined && userStore.user?.id === task.value.staff.id,
)
const projectInfo = computed(() =>
  task.value ? projectsStore.byId(task.value.project.id) : undefined,
)
</script>

<template>
  <el-page-header class="mb-4" @back="router.push('/')">
    <template #content>
      <span class="inline-flex items-center gap-2">
        <AppIcon name="Timer" />
        Task Record
      </span>
    </template>
    <template #extra>
      <el-button v-if="canEdit" @click="router.push(`/tasks/ref/${route.params.sqid}/edit`)">
        Edit
      </el-button>
    </template>
  </el-page-header>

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
