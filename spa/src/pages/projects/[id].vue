<script setup lang="ts">
import { computed, watch, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiProjectsGetProject, easlwebApiProjectsProjectClients } from '~/client'
import ActivityList from '~/components/activity/ActivityList.vue'
import TargetProgressCard from '~/components/targets/TargetProgressCard.vue'
import { useActivityFeed } from '~/composables/useActivityFeed'
import { useDetail } from '~/composables/useDetail'

const route = useRoute('/projects/[id]')
const router = useRouter()

const projectId = computed(() => Number(route.params.id))

const { data: project, loading, error, reload } = useDetail(async () => {
  const result = await easlwebApiProjectsGetProject<true>({
    path: { project_id: projectId.value },
  })
  return result.data
})

// Clients with recent case notes in this project (issue #35): the second
// navigation step home -> project -> client. Each client links to their
// page with the project in the query so it can scope the notes shown.
const {
  data: projectClients,
  loading: clientsLoading,
  error: clientsError,
  reload: reloadClients,
} = useDetail(async () => {
  const result = await easlwebApiProjectsProjectClients<true>({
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

// vue-router reuses this component across /projects/:id navigations, so the
// mount-time fetches must be re-run on param change (same guard as the
// client detail page).
watch(() => route.params.id, (id, old) => {
  if (id !== old) {
    void reload()
    void reloadClients()
  }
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

    <el-card shadow="never" header="Clients with recent case notes" class="mb-4">
      <el-alert v-if="clientsError" type="error" :title="clientsError" :closable="false" />
      <el-skeleton v-else-if="clientsLoading" :rows="3" animated />
      <el-empty
        v-else-if="!projectClients?.length"
        description="No clients with case notes in this project yet"
      />
      <template v-else>
        <div
          v-for="entry in projectClients"
          :key="entry.sqid"
          class="client-entry"
        >
          <RouterLink
            class="client-entry__name"
            :to="`/clients/ref/${entry.sqid}?project=${projectId}`"
          >
            {{ entry.display_name }}
          </RouterLink>
          <ul class="client-entry__notes">
            <li v-for="note in entry.recent_notes" :key="note.sqid">
              <RouterLink :to="`/notes/ref/${note.sqid}`">
                {{ note.summary }}
              </RouterLink>
              <span class="client-entry__note-meta">— {{ note.author }}</span>
            </li>
          </ul>
        </div>
      </template>
    </el-card>

    <ActivityList
      :activities="activities"
      :loading="feedLoading"
      :error="feedError"
    />
  </template>
</template>

<style scoped>
.client-entry + .client-entry {
  margin-top: 1rem;
}

.client-entry__name {
  font-weight: 600;
}

.client-entry__notes {
  margin: 0.35rem 0 0;
  padding-left: 1.25rem;
}

.client-entry__notes li {
  margin-bottom: 0.25rem;
}

.client-entry__note-meta {
  color: var(--ep-text-color-secondary);
  font-size: 0.85rem;
}
</style>
