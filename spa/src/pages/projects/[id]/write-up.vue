<script setup lang="ts">
import type { MemoOut } from '~/client'
import { Download } from '@element-plus/icons-vue'
import { useDebounceFn } from '@vueuse/core'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import {
  easlwebApiClientsSearchClients,
  easlwebApiMemosCreateMemo,
  easlwebApiMemosDeleteMemo,
  easlwebApiMemosGetMemo,
  easlwebApiMemosListMemos,
  easlwebApiMemosUpdateMemo,
  easlwebApiNotesCreateNote,
  easlwebApiNotesDeleteNote,
  easlwebApiNotesGetNote,
  easlwebApiNotesUpdateNote,
  easlwebApiProjectsGetProject,
  easlwebApiProjectsProjectClients,
} from '~/client'
import RichTextEditor from '~/components/ui/RichTextEditor.vue'
import { useWriteUpEngine } from '~/composables/useWriteUpEngine'
import { formatDate, formatDateTime } from '~/lib/activity'
import { useDraftsStore } from '~/stores/drafts'
import { useUserStore } from '~/stores/user'

/**
 * Meeting Write Up page (issue #68).
 *
 * Staff write up hand-written field notes for one project as a cohesive
 * document: an optional Project Memo plus one CaseNote section per client.
 *
 * The save engine — section/memo state, dirty tracking, draft mirroring,
 * flush/retry, restore and reconciliation — lives in `useWriteUpEngine`
 * (extracted in #77 so it can be tested headlessly). This page owns routing,
 * loading, the client picker and template wiring, and injects the engine's
 * dependencies: project id, page generation, the drafts store, the generated
 * API functions and the online flag.
 */

const route = useRoute('/projects/[id]/write-up')
const router = useRouter()

const projectId = computed(() => Number(route.params.id))

// Staff-only page: external clinicians get a clear notice; the API enforces
// the same boundary (backstop).
const userStore = useUserStore()
void userStore.fetchUser()
const isStaff = computed(() => userStore.user != null && userStore.user.user_type !== 'EXTERNAL')

const drafts = useDraftsStore()

const loading = ref(true)
const loadError = ref('')
const serverOffline = ref(false)
const projectName = ref('')

/** Bumped whenever the page switches project; in-flight saves from the old
 * project must never apply their responses to the new project's state. */
const pageGeneration = ref(0)

const online = ref(navigator.onLine)

const recentClients = ref<Array<{ id: number, sqid: string, display_name: string }>>([])
const searchResults = ref<Array<{ id: number, sqid: string, display_name: string }>>([])
const searching = ref(false)
const selectedClientSqid = ref('')

const engine = useWriteUpEngine({
  projectId,
  pageGeneration,
  drafts,
  api: {
    createMemo: easlwebApiMemosCreateMemo,
    updateMemo: easlwebApiMemosUpdateMemo,
    deleteMemo: easlwebApiMemosDeleteMemo,
    getMemo: easlwebApiMemosGetMemo,
    createNote: easlwebApiNotesCreateNote,
    updateNote: easlwebApiNotesUpdateNote,
    deleteNote: easlwebApiNotesDeleteNote,
    getNote: easlwebApiNotesGetNote,
  },
  online,
})

const {
  memo,
  sections,
  meetingDate,
  memoStatus,
  noteStatus,
  onMemoTitleEdit,
  onMemoContentEdit,
  onNoteEdit,
  addMemo,
  addSection,
  canStartNewWriteUp,
  startNewWriteUp,
  retryMemo,
  retrySection,
  deleteMemo,
  deleteSection,
  reportUrl,
  downloadingReport,
  downloadReport,
  flushAllLocal,
  flushAllDirty,
  restoreMemo,
  restoreNoteDrafts,
  reconcileAfterLoad,
  onOnline,
  onOffline,
  onPageHide,
  onVisibilityChange,
  onBeforeUnload,
  reset: resetEngine,
} = engine

const subtitle = computed(() =>
  `${projectName.value ? `${projectName.value} — ` : ''}write up meeting notes for the contracting body. Each section saves automatically as you type; nothing is lost if you go offline or close your laptop.`,
)

async function load() {
  loading.value = true
  loadError.value = ''
  serverOffline.value = false
  const pid = projectId.value
  // Bind the drafts store to the signed-in account before hydrating: until
  // the user is known, persisted drafts may belong to a different user of
  // this browser (the store also gates reads, this removes the race).
  await userStore.fetchUser()
  if (pid !== projectId.value)
    return
  let serverAvailable = false
  let memoList: MemoOut[] = []
  try {
    const [projectResult, clientsResult, memosResult] = await Promise.all([
      easlwebApiProjectsGetProject<true>({ path: { project_id: pid }, throwOnError: true }),
      easlwebApiProjectsProjectClients<true>({ path: { project_id: pid }, throwOnError: true }),
      easlwebApiMemosListMemos<true>({ query: { project_id: pid }, throwOnError: true }),
    ])
    if (pid !== projectId.value)
      return
    projectName.value = projectResult.data.name
    recentClients.value = clientsResult.data
    memoList = memosResult.data
    serverAvailable = true
  }
  catch {
    if (pid !== projectId.value)
      return
    // Offline (or backend unreachable): local drafts still hydrate below —
    // navigating within the loaded SPA must reach its drafts without the
    // network. Only a cold start with no connection cannot reach the SPA.
  }
  restoreMemo(memoList, serverAvailable)
  await restoreNoteDrafts(pid)
  if (pid !== projectId.value)
    return
  if (!serverAvailable) {
    serverOffline.value = true
    if (drafts.writeUpKeys(pid).length === 0) {
      loadError.value
        = 'Cannot reach the server, and there are no drafts saved on this device for this project. Reconnect to load it.'
    }
  }
  // Reconcile unverified restores and complete interrupted saves (no-op when
  // offline — reconnect re-runs them).
  reconcileAfterLoad()
  loading.value = false
}

// --- client sections -------------------------------------------------------

const clientOptions = computed(() => {
  const sectioned = new Set(sections.map(s => s.clientSqid))
  const seen = new Set<string>()
  const options: Array<{
    id: number
    sqid: string
    display_name: string
    disabled: boolean
  }> = []
  for (const client of [...recentClients.value, ...searchResults.value]) {
    if (seen.has(client.sqid))
      continue
    seen.add(client.sqid)
    options.push({ ...client, disabled: sectioned.has(client.sqid) })
  }
  return options
})

const runSearch = useDebounceFn(async (query: string) => {
  const trimmed = query.trim()
  if (trimmed.length < 2) {
    searchResults.value = []
    return
  }
  searching.value = true
  try {
    const { data } = await easlwebApiClientsSearchClients<true>({
      query: { q: trimmed },
      throwOnError: true,
    })
    searchResults.value = data
  }
  catch {
    // Offline search is an accepted degradation (issue #68): recent clients
    // remain available, unlisted clients wait for signal.
    searchResults.value = []
  }
  finally {
    searching.value = false
  }
}, 300)

function onClientSelected(sqid: string) {
  selectedClientSqid.value = ''
  if (!sqid)
    return
  if (sections.some(s => s.clientSqid === sqid))
    return
  const client = clientOptions.value.find(c => c.sqid === sqid)
  if (!client)
    return
  addSection(client, true)
}

// --- lifecycle -------------------------------------------------------------

function resetPage() {
  pageGeneration.value++
  resetEngine()
  searchResults.value = []
  selectedClientSqid.value = ''
  projectName.value = ''
}

onMounted(() => {
  window.addEventListener('online', onOnline)
  window.addEventListener('offline', onOffline)
  window.addEventListener('pagehide', onPageHide)
  window.addEventListener('beforeunload', onBeforeUnload)
  document.addEventListener('visibilitychange', onVisibilityChange)
  void load()
})

onBeforeUnmount(() => {
  window.removeEventListener('online', onOnline)
  window.removeEventListener('offline', onOffline)
  window.removeEventListener('pagehide', onPageHide)
  window.removeEventListener('beforeunload', onBeforeUnload)
  document.removeEventListener('visibilitychange', onVisibilityChange)
})

onBeforeRouteLeave(async () => {
  // Drafts persist locally, so leaving is always safe; push pending work out
  // without blocking navigation on failure.
  flushAllLocal()
  try {
    await flushAllDirty()
  }
  catch {
    // Errors are already surfaced per-section.
  }
})

// vue-router reuses this component across /projects/:id/write-up navigations.
watch(() => route.params.id, (id, old) => {
  if (id !== old) {
    resetPage()
    void load()
  }
})
</script>

<template>
  <el-page-header
    content="Write Up"
    class="mb-4"
    @back="router.push(`/projects/${projectId}`)"
  >
    <template #extra>
      <el-tag :type="online ? 'success' : 'info'" effect="plain" class="mr-2">
        {{ online ? 'Online' : 'Offline' }}
      </el-tag>
      <!-- Staff-only, like the page itself: the API remains the backstop. -->
      <el-button
        v-if="isStaff"
        :disabled="!reportUrl"
        :loading="downloadingReport"
        :icon="Download"
        type="primary"
        @click="downloadReport"
      >
        Word Report
      </el-button>
    </template>
  </el-page-header>

  <el-alert v-if="loadError" type="error" :title="loadError" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="8" animated />
  <el-alert
    v-else-if="!isStaff"
    type="warning"
    title="Write Up is staff-only"
    description="External clinicians have read-only access; ask EASL staff to write up meeting notes."
    :closable="false"
  />

  <template v-else>
    <el-alert
      v-if="serverOffline"
      class="mb-4"
      type="warning"
      title="Can't reach the server — showing drafts saved on this device. Changes will sync when you reconnect."
      :closable="false"
    />
    <el-alert
      v-if="!drafts.isDurable"
      class="mb-4"
      type="warning"
      title="This browser is blocking local drafts (storage unavailable) — unsaved text will be lost if the page closes before it syncs."
      :closable="false"
    />

    <p class="mb-4 text-sm text-gray-500">
      {{ subtitle }}
    </p>

    <el-collapse class="mb-4">
      <el-collapse-item name="meeting-date">
        <template #title>
          <span class="flex items-center gap-2">
            Meeting date
            <el-tag v-if="meetingDate" size="small" effect="plain">
              {{ formatDate(meetingDate) }}
            </el-tag>
          </span>
        </template>
        <div class="flex items-center gap-3">
          <el-date-picker
            v-model="meetingDate"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="Meeting date"
            clearable
          />
          <el-text size="small" type="info">
            Defaults to today; applies to sections created from now on.
          </el-text>
        </div>
      </el-collapse-item>
    </el-collapse>

    <el-card v-if="memo.show" shadow="never" class="mb-4">
      <template #header>
        <div class="flex items-center justify-between gap-2">
          <span class="font-semibold">Project Memo</span>
          <span class="flex items-center gap-2">
            <el-tag
              v-if="memoStatus().show"
              :type="memoStatus().tag"
              size="small"
              effect="plain"
            >
              {{ memoStatus().text }}
            </el-tag>
            <el-button
              v-if="canStartNewWriteUp"
              size="small"
              @click="startNewWriteUp"
            >
              New write-up
            </el-button>
            <el-button
              v-if="memo.status === 'error'"
              size="small"
              type="danger"
              plain
              @click="retryMemo"
            >
              Retry
            </el-button>
            <el-button size="small" type="danger" text @click="deleteMemo">
              Delete
            </el-button>
          </span>
        </div>
      </template>

      <el-alert v-if="memo.restoredAt" type="info" class="mb-3" :closable="true">
        <template #title>
          Draft restored from {{ formatDateTime(memo.restoredAt) }}
        </template>
      </el-alert>

      <el-input
        :model-value="memo.title"
        maxlength="150"
        show-word-limit
        placeholder="Memo title — e.g. Monthly meeting with the contracting body"
        class="mb-3"
        @update:model-value="onMemoTitleEdit"
      />
      <RichTextEditor
        :model-value="memo.content"
        placeholder="Meeting description, attendees, location, topics, training delivered…"
        @update:model-value="onMemoContentEdit"
      />
    </el-card>

    <el-card v-else shadow="never" class="mb-4">
      <div class="flex flex-wrap items-center gap-3">
        <el-button type="primary" plain @click="addMemo">
          Add Project Memo
        </el-button>
        <el-text type="info" size="small">
          Optional: information pertinent to the contracting body (meeting
          description, attendees, topics, training delivered).
        </el-text>
      </div>
    </el-card>

    <el-card v-for="s in sections" :key="s.key" shadow="never" class="mb-4">
      <template #header>
        <div class="flex items-center justify-between gap-2">
          <span class="font-semibold">{{ s.clientName }}</span>
          <span class="flex items-center gap-2">
            <el-tag
              v-if="noteStatus(s).show"
              :type="noteStatus(s).tag"
              size="small"
              effect="plain"
            >
              {{ noteStatus(s).text }}
            </el-tag>
            <el-button
              v-if="s.status === 'error'"
              size="small"
              type="danger"
              plain
              @click="retrySection(s)"
            >
              Retry
            </el-button>
            <el-button size="small" type="danger" text @click="deleteSection(s)">
              Delete
            </el-button>
          </span>
        </div>
      </template>

      <el-alert v-if="s.restoredAt" type="info" class="mb-3" :closable="true">
        <template #title>
          Draft restored from {{ formatDateTime(s.restoredAt) }}
        </template>
      </el-alert>

      <RichTextEditor
        :model-value="s.content"
        placeholder="Write up the notes for this client…"
        :autofocus="s.autofocus"
        @update:model-value="(value: string) => onNoteEdit(s, value)"
      />
    </el-card>

    <el-card shadow="never">
      <div class="flex flex-wrap items-center gap-3">
        <span class="text-sm">Add a client section</span>
        <el-select
          v-model="selectedClientSqid"
          filterable
          remote
          clearable
          :reserve-keyword="false"
          :remote-method="runSearch"
          :loading="searching"
          placeholder="Pick from recent clients or search…"
          class="w-80"
          @change="onClientSelected"
        >
          <el-option
            v-for="c in clientOptions"
            :key="c.sqid"
            :label="c.display_name"
            :value="c.sqid"
            :disabled="c.disabled"
          />
        </el-select>
      </div>
    </el-card>
  </template>
</template>
