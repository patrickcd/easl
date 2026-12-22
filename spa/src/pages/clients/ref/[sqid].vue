<script setup lang="ts">
import { Timer } from '@element-plus/icons-vue'
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiClientsGetClient } from '~/client'
import ActivityList from '~/components/activity/ActivityList.vue'
import { useActivityFeed } from '~/composables/useActivityFeed'
import { useDetail } from '~/composables/useDetail'
import { DEFAULT_ACTIVITY_FILTERS, formatDate, identityStatusTag } from '~/lib/activity'
import { useProjectsStore } from '~/stores/projects'

const route = useRoute('/clients/ref/[sqid]')
const router = useRouter()

const { data: client, loading, error, reload } = useDetail(async () => {
  const result = await easlwebApiClientsGetClient<true>({
    path: { client_id: route.params.sqid },
  })
  return result.data
})

// Issue #35: reached from a project page via ?project=<id>, the client page
// is project-scoped — it lists the client's recent case notes for that
// project, and back returns to the project.
const projectId = computed(() => {
  const raw = route.query.project
  const n = typeof raw === 'string' ? Number(raw) : Number.NaN
  return Number.isInteger(n) && n > 0 ? n : null
})

const projectsStore = useProjectsStore()
onMounted(() => {
  if (projectId.value)
    void projectsStore.fetchProjects()
})
const projectName = computed(() =>
  projectId.value ? projectsStore.byId(projectId.value)?.name ?? null : null,
)

// The project-scoped case-note list (numeric ids resolved once loaded).
const {
  activities: projectNotes,
  loading: notesLoading,
  error: notesError,
  fetchActivities: fetchProjectNotes,
} = useActivityFeed(() => ({
  clientId: client.value?.id,
  projectId: projectId.value ?? undefined,
  limit: 10,
}))

watch(client, (loaded) => {
  if (loaded && projectId.value)
    // All authors: the project page lists notes by every staff member, so
    // the client page must too, or click-through would show an empty list.
    void fetchProjectNotes({ ...DEFAULT_ACTIVITY_FILTERS, type: 'note', mine: false })
})

function goBack() {
  void router.push(projectId.value ? `/projects/${projectId.value}` : '/')
}

// vue-router reuses this component instance when navigating between clients
// (e.g. clicking another client's name in the activity feed), so the
// mount-time fetch must be re-run on param change.
watch(() => route.params.sqid, (sqid, old) => {
  if (sqid !== old)
    void reload()
})

// The client's recent activity feed (numeric id resolved once the client
// is loaded); same 10-item window as the Django profile page.
const {
  activities,
  loading: feedLoading,
  error: feedError,
  fetchActivities,
} = useActivityFeed(() => ({ clientId: client.value?.id, limit: 10 }))

// Refetch the feed whenever the client record is (re)loaded — this covers
// both the initial load and navigation to a different client.
watch(client, (loaded) => {
  if (loaded)
    void fetchActivities()
})

const statusTag = computed(() =>
  client.value ? identityStatusTag(client.value.identity_status) : null,
)
</script>

<template>
  <el-page-header class="mb-4" @back="goBack">
    <template #content>
      <span class="inline-flex items-center gap-2">
        <AppIcon name="User" />
        {{ client?.display_name ?? 'Client' }}
      </span>
    </template>
    <template #extra>
      <el-button type="primary" :icon="Timer" @click="router.push(`/tasks/new?sqid=${route.params.sqid}`)">
        Log Task
      </el-button>
    </template>
  </el-page-header>

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <template v-else-if="client">
    <el-row :gutter="16" class="mb-4">
      <el-col :xs="24" :md="12">
        <el-card shadow="never" header="Client Information" class="mb-4">
          <el-descriptions :column="1" border>
            <el-descriptions-item label="Full Name">
              {{ [client.first_name, client.last_name].filter(Boolean).join(' ') || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="Street Name / Alias">
              {{ client.alias || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="Identity Status">
              <el-tag v-if="statusTag" :type="statusTag.type" size="small">
                {{ statusTag.label }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="Date of Birth">
              {{ client.dob ? formatDate(client.dob) : '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="Chain ID">
              {{ client.chain_id || '—' }}
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="12">
        <el-card shadow="never" header="Additional Details" class="mb-4">
          <el-descriptions :column="1" border>
            <el-descriptions-item label="Borough">
              {{ client.borough_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="Identifying Features">
              <span v-if="client.identifying_features" class="whitespace-pre-wrap">
                {{ client.identifying_features }}
              </span>
              <template v-else>
                —
              </template>
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
    </el-row>

    <el-card
      v-if="projectId"
      shadow="never"
      class="mb-4"
    >
      <template #header>
        Recent case notes<template v-if="projectName">
          in {{ projectName }}
        </template>
      </template>
      <el-alert v-if="notesError" type="error" :title="notesError" :closable="false" />
      <el-skeleton v-else-if="notesLoading" :rows="3" animated />
      <el-empty v-else-if="!projectNotes.length" description="No case notes in this project yet" />
      <ul v-else class="project-notes">
        <li v-for="note in projectNotes" :key="note.sqid">
          <RouterLink :to="`/notes/ref/${note.sqid}`">
            {{ note.summary }}
          </RouterLink>
          <span class="project-notes__meta">— {{ note.actor }}</span>
        </li>
      </ul>
    </el-card>

    <ActivityList
      :activities="activities"
      :loading="feedLoading"
      :error="feedError"
      :current-client-sqid="route.params.sqid"
    />
  </template>
</template>

<style scoped>
.project-notes {
  margin: 0;
  padding-left: 1.25rem;
}

.project-notes li {
  margin-bottom: 0.25rem;
}

.project-notes__meta {
  color: var(--ep-text-color-secondary);
  font-size: 0.85rem;
}
</style>
