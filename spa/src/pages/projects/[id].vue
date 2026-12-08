<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiProjectsGetProject } from '~/client'
import ActivityList from '~/components/activity/ActivityList.vue'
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
      <el-button tag="a" :href="`/task/new/?project_id=${projectId}`" type="primary">
        Log Task
      </el-button>
    </template>
  </el-page-header>

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <template v-else-if="project">
    <el-row :gutter="16" class="mb-4">
      <el-col :xs="24" :md="12">
        <el-card shadow="never" header="Project Information" class="mb-4">
          <el-descriptions :column="1" border>
            <el-descriptions-item label="Project Name">
              {{ project.name }}
            </el-descriptions-item>
            <el-descriptions-item label="Contract">
              {{ project.contract_name || '—' }}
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
      </el-col>
      <el-col :xs="24" :md="12">
        <el-card shadow="never" header="Quick Links">
          <el-link
            v-if="project.contract_id"
            :href="`/reports/contract/${project.contract_id}/`"
            type="primary"
          >
            Contract Report{{ project.contract_name ? ` (${project.contract_name})` : '' }}
          </el-link>
          <span v-else>No contract reports available.</span>
        </el-card>
      </el-col>
    </el-row>

    <ActivityList
      :activities="activities"
      :loading="feedLoading"
      :error="feedError"
    />
  </template>
</template>
