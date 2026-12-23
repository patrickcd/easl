<script setup lang="ts">
import type { MemoOut } from '~/client'
import { storeToRefs } from 'pinia'
import { computed, ref, shallowRef, watch, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiMemosListMemos, easlwebApiProjectsGetProject, easlwebApiProjectsProjectClients } from '~/client'
import { useDetail } from '~/composables/useDetail'
import { formatDateTime } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { useDraftsStore } from '~/stores/drafts'
import { useUserStore } from '~/stores/user'

const route = useRoute('/projects/[id]/')
const router = useRouter()

const projectId = computed(() => Number(route.params.id))

// The Write Up page is staff-only (external clinicians never see the button;
// the API remains the backstop).
const userStore = useUserStore()
const { user } = storeToRefs(userStore)
void userStore.fetchUser()
const isStaff = computed(() => user.value != null && user.value.user_type !== 'EXTERNAL')

// Resume discoverability (issue #68): drafts live in the shared store, so a
// return visit to the project surfaces unfinished write-up work saved on
// this device. Reactive: the hint disappears once the drafts are saved
// through and cleared.
const draftsStore = useDraftsStore()
const hasWriteUpDrafts = computed(() =>
  isStaff.value && draftsStore.writeUpKeys(projectId.value).length > 0,
)

const { data: project, loading, error, reload } = useDetail(async () => {
  const result = await easlwebApiProjectsGetProject<true>({
    path: { project_id: projectId.value },
  })
  return result.data
})

// Clients with case notes in this project (issue #72): the second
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

// Project memos (issue #72) replace the activity feed on this page. The
// fetch waits until the project is confirmed to exist, and a sequence
// guard drops stale responses across rapid project-to-project navigation.
const memos = shallowRef<MemoOut[]>()
const memosLoading = ref(false)
const memosError = ref('')
let memosRequestId = 0

async function fetchMemos(): Promise<void> {
  const requestId = ++memosRequestId
  memosLoading.value = true
  memosError.value = ''
  try {
    const result = await easlwebApiMemosListMemos<true>({
      query: { project_id: projectId.value },
    })
    if (requestId === memosRequestId)
      memos.value = result.data
  }
  catch (err) {
    if (requestId === memosRequestId)
      memosError.value = extractErrorMessage(err)
  }
  finally {
    if (requestId === memosRequestId)
      memosLoading.value = false
  }
}

watchEffect(() => {
  // Wait until the project is confirmed to exist before querying its memos.
  if (project.value)
    void fetchMemos()
})

// vue-router reuses this component across /projects/:id navigations, so the
// mount-time fetches must be re-run on param change (same guard as the
// client detail page). Memos refetch via the watchEffect above, once the
// reloaded project confirms the new id exists.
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
      <el-button
        v-if="isStaff"
        type="warning"
        @click="router.push(`/projects/${projectId}/write-up`)"
      >
        Write Up
      </el-button>
    </template>
  </el-page-header>

  <el-alert
    v-if="hasWriteUpDrafts"
    class="mb-4"
    type="info"
    :closable="false"
    show-icon
  >
    <template #title>
      You have an unfinished write-up saved on this device.
      <el-button link type="primary" @click="router.push(`/projects/${projectId}/write-up`)">
        Continue
      </el-button>
    </template>
  </el-alert>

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

    <el-card shadow="never" header="Recent Clients" class="mb-4">
      <el-alert v-if="clientsError" type="error" :title="clientsError" :closable="false" />
      <el-skeleton v-else-if="clientsLoading" :rows="3" animated />
      <el-empty
        v-else-if="!projectClients?.length"
        description="No clients with case notes in this project yet"
      />
      <el-row v-else :gutter="16">
        <el-col
          v-for="entry in projectClients"
          :key="entry.sqid"
          :span="8"
          :xs="24"
          class="mb-4"
        >
          <!-- A real link, not a click handler: middle-click / new tab and
               keyboard navigation keep working. -->
          <RouterLink
            class="client-card-link"
            :to="`/clients/ref/${entry.sqid}?project=${projectId}`"
          >
            <el-card shadow="hover" class="client-card">
              {{ entry.display_name }}
            </el-card>
          </RouterLink>
        </el-col>
      </el-row>
    </el-card>

    <el-card shadow="never" header="Project Memos" class="mb-4">
      <el-alert v-if="memosError" type="error" :title="memosError" :closable="false" />
      <el-skeleton v-else-if="memosLoading" :rows="3" animated />
      <el-empty
        v-else-if="!memos?.length"
        description="No memos recorded for this project yet"
      />
      <template v-else>
        <article v-for="memo in memos" :key="memo.sqid" class="memo">
          <h3 class="memo__title">
            {{ memo.title }}
          </h3>
          <p class="memo__meta">
            {{ memo.created_by.full_name }} · {{ formatDateTime(memo.created_at) }}
          </p>
          <p class="memo__content">
            {{ memo.content }}
          </p>
        </article>
      </template>
    </el-card>
  </template>
</template>

<style scoped>
/* The card link fills the column; strip the anchor chrome so the el-card
   styling reads through (same pattern as the home page's project cards). */
.client-card-link {
  display: block;
  height: 100%;
  color: inherit;
  text-decoration: none;
}

.client-card {
  height: 100%;
}

.memo + .memo {
  margin-top: 1.5rem;
  padding-top: 1.5rem;
  border-top: 1px solid var(--ep-border-color);
}

.memo__title {
  margin: 0;
  font-size: 1rem;
  font-weight: 600;
}

.memo__meta {
  margin: 0.25rem 0 0.5rem;
  font-size: 0.85rem;
  color: var(--ep-text-color-secondary);
}

.memo__content {
  margin: 0;
  white-space: pre-wrap;
}
</style>
