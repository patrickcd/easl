<script setup lang="ts">
import { Download } from '@element-plus/icons-vue'
import { useDebounceFn } from '@vueuse/core'
import { ElMessageBox } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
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
import { formatDate } from '~/lib/activity'
import { useUserStore } from '~/stores/user'

/**
 * Meeting Write Up page.
 *
 * This page is the edit/update view for a Memo: the memo is the meeting
 * record (the anchor), and each linked CaseNote is a section of the same
 * document. On load the project's newest memo and its linked notes are
 * adopted as one cohesive, editable document; every edit auto-saves to the
 * server (the only durable store — there are no local drafts).
 *
 * Unsaved work is guarded at the boundaries instead: leaving the page (or
 * closing the tab) with unsynced edits asks for confirmation, and a
 * confirmed leave discards them. Offline edits are PATCHes queued in memory
 * with retry/backoff — a closed laptop that reopens on the same page
 * commits them when connectivity returns.
 */

const route = useRoute('/projects/[id]/write-up')
const router = useRouter()

const projectId = computed(() => Number(route.params.id))

// Staff-only page: external clinicians get a clear notice; the API enforces
// the same boundary (backstop).
const userStore = useUserStore()
const isStaff = computed(() => userStore.user != null && userStore.user.user_type !== 'EXTERNAL')

const loading = ref(true)
const loadError = ref('')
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
  autoTitle,
  memoStatus,
  noteStatus,
  onMemoTitleEdit,
  onMemoContentEdit,
  onNoteEdit,
  onMeetingDateChange,
  addSection,
  canStartNewMeeting,
  startNewMeeting,
  retryMemo,
  retrySection,
  deleteMemo,
  deleteSection,
  reportUrl,
  downloadingReport,
  downloadReport,
  flushAllDirty,
  onOnline,
  onOffline,
  onPageHide,
  onVisibilityChange,
  onBeforeUnload,
  reset: resetEngine,
} = engine

async function load() {
  loading.value = true
  loadError.value = ''
  const pid = projectId.value
  await userStore.fetchUser()
  if (pid !== projectId.value)
    return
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
    // Adopt the newest memo and its linked notes as the session document.
    // Throws if the server becomes unreachable mid-load: the whole load is
    // retried rather than showing a silently partial document.
    await engine.adoptServerState(memosResult.data)
  }
  catch {
    if (pid !== projectId.value)
      return
    loadError.value = 'Cannot reach the server. Check your connection and try again.'
  }
  loading.value = false
}

function retryLoad() {
  resetPage()
  void load()
}

// --- leaving with unsaved work ----------------------------------------------

/**
 * Confirmation guard for route navigation: nothing is persisted locally, so
 * leaving with unsynced edits needs an explicit decision. A confirmed leave
 * discards them — what has already synced stays on the server.
 */
async function confirmLeave(): Promise<boolean> {
  const unsaved = engine.unsavedWorkParts()
  if (unsaved.length === 0)
    return true
  // Best effort: whatever lands before the navigation completes persists.
  void flushAllDirty()
  try {
    await ElMessageBox.confirm(
      `Changes to ${unsaved.join(' and ')} have not finished syncing to the server. Leave anyway? Unsynced edits will be lost.`,
      'Unsaved changes',
      {
        type: 'warning',
        confirmButtonText: 'Keep editing',
        cancelButtonText: 'Leave anyway',
        distinguishCancelAndClose: true,
      },
    )
    return false // "Keep editing" → stay
  }
  catch (action) {
    // Explicit "Leave anyway" → leave; dismissing the dialog → stay.
    return action === 'cancel'
  }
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
    // Offline search is an accepted degradation: recent clients remain
    // available, unlisted clients wait for signal.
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

/**
 * Tab close / reload: the browser's native dialog guards unsynced edits
 * (the message text is not customisable), and one keepalive flush runs
 * best-effort in parallel — whatever lands persists.
 */
function onBeforeUnloadGuard(e: BeforeUnloadEvent) {
  if (engine.hasUnsavedWork()) {
    e.preventDefault()
    e.returnValue = ''
  }
  onBeforeUnload()
}

onMounted(() => {
  window.addEventListener('online', onOnline)
  window.addEventListener('offline', onOffline)
  window.addEventListener('pagehide', onPageHide)
  window.addEventListener('beforeunload', onBeforeUnloadGuard)
  document.addEventListener('visibilitychange', onVisibilityChange)
  void load()
})

onBeforeUnmount(() => {
  window.removeEventListener('online', onOnline)
  window.removeEventListener('offline', onOffline)
  window.removeEventListener('pagehide', onPageHide)
  window.removeEventListener('beforeunload', onBeforeUnloadGuard)
  document.removeEventListener('visibilitychange', onVisibilityChange)
})

// Both guards: vue-router reuses this component, so navigating between two
// projects' write-up pages is an update, not a leave — same confirmation.
onBeforeRouteLeave(async () => confirmLeave())
onBeforeRouteUpdate(async () => confirmLeave())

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

  <el-alert v-if="loadError" type="error" :title="loadError" :closable="false">
    <el-button size="small" type="primary" plain class="mt-2" @click="retryLoad">
      Retry
    </el-button>
  </el-alert>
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
      v-if="!online"
      class="mb-4"
      type="warning"
      title="Working offline — edits are queued and will upload when you reconnect. Stay on this page if you can."
      :closable="false"
    />

    <h2 v-if="projectName" class="mb-4 text-lg font-medium">
      {{ projectName }}
    </h2>

    <el-collapse class="mb-4">
      <el-collapse-item name="meeting-date">
        <template #title>
          <span class="flex items-center gap-2">
            Meeting date
            <el-tag v-if="memo.meetingDate" size="small" effect="plain">
              {{ formatDate(memo.meetingDate) }}
            </el-tag>
          </span>
        </template>
        <div class="flex items-center gap-3">
          <el-date-picker
            v-model="memo.meetingDate"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="Meeting date"
            clearable
            @change="onMeetingDateChange"
          />
          <el-text size="small" type="info">
            Applies to the memo and every case note in this write-up.
          </el-text>
        </div>
      </el-collapse-item>
    </el-collapse>

    <!-- Not a card, on purpose: the tinted panel visually separates the memo
         (the meeting record / anchor) from the per-client CaseNote cards
         below. -->
    <section class="mb-4 rounded-lg bg-gray-50 p-4">
      <WriteUpSectionHeader
        title="Project Memo"
        class="mb-3"
        :status="memoStatus()"
        :show-retry="memo.status === 'error'"
        @retry="retryMemo"
        @delete="deleteMemo"
      >
        <el-button v-if="canStartNewMeeting" size="small" @click="startNewMeeting">
          New meeting
        </el-button>
      </WriteUpSectionHeader>

      <el-input
        :model-value="memo.title"
        size="large"
        maxlength="150"
        show-word-limit
        :placeholder="autoTitle"
        class="mb-3"
        @update:model-value="onMemoTitleEdit"
      />
      <RichTextEditor
        :model-value="memo.content"
        placeholder="Meeting description, attendees, location, topics, training delivered…"
        @update:model-value="onMemoContentEdit"
      />
    </section>

    <h3>Case Notes</h3>

    <el-card v-for="s in sections" :key="s.key" shadow="never" class="mb-4">
      <template #header>
        <WriteUpSectionHeader
          :title="s.clientName"
          :status="noteStatus(s)"
          :show-retry="s.status === 'error'"
          @retry="retrySection(s)"
          @delete="deleteSection(s)"
        />
      </template>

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

<style scoped>
/* Element Plus gives .ep-card__body overflow: auto. These cards grow with
   their content, so a scroll container is never wanted here — and when the
   body lands on a fractional width, Chrome rounds scrollWidth up and
   clientWidth down, turning a 0.3px rounding artifact into a phantom 1px
   horizontal scrollbar. (The memo panel never shows it: it is a plain
   section with overflow: visible.) */
:deep(.ep-card__body) {
  overflow: hidden;
}
</style>
