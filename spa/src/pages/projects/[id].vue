<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiProjectsGetProject } from '~/client'
import ActivityList from '~/components/activity/ActivityList.vue'
import TargetProgressCard from '~/components/targets/TargetProgressCard.vue'
import { useActivityFeed } from '~/composables/useActivityFeed'
import { useDetail } from '~/composables/useDetail'

const route = useRoute('/projects/[id]')
const router = useRouter()

const projectId = computed(() => Number(route.params.id))

const { data: project, loading, error } = useDetail(async () => {
  const result = await easlwebApiProjectsGetProject<true>({
    path: { project_id: projectId.value },
  })
  return result.data
})

const {
  activities,
  loading: feedLoading,
  error: feedError,
  fetchActivities,
} = useActivityFeed(() => ({ projectId: projectId.value, limit: 10 }))

watchEffect(() => {
  // Wait until the project is confirmed to exist before querying its feed.
  if (project.value)
    void fetchActivities()
})
</script>

<template>
  <el-page-header
    :content="project?.name ?? 'Project'"
    class="mb-4"
    @back="router.push('/')"
  >
    <template #extra>
      <el-button type="primary" @click="router.push(`/tasks/new?project_id=${projectId}`)">
        Log Task
      </el-button>
    </template>
  </el-page-header>

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <template v-else-if="project">
    <el-card shadow="never" header="Project Information" class="mb-4">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="Project Name">
          {{ project.name }}
        </el-descriptions-item>
        <el-descriptions-item label="Contract">
          <RouterLink v-if="project.contract_id" :to="`/contracts/${project.contract_id}`">
            {{ project.contract_name }}
          </RouterLink>
          <span v-else>—</span>
        </el-descriptions-item>
        <el-descriptions-item label="Lead Practitioner">
          {{ project.lead_practitioner?.full_name || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="Chain Borough Required">
          <el-tag :type="project.chain_borough_required ? 'success' : 'info'" size="small">
            {{ project.chain_borough_required ? 'Yes' : 'No' }}
          </el-tag>
        </el-descriptions-item>
      </el-descriptions>
    </el-card>

    <TargetProgressCard :project-id="projectId" />

    <ActivityList
      :activities="activities"
      :loading="feedLoading"
      :error="feedError"
    />
  </template>
</template>
