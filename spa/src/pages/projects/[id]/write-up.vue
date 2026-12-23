<script setup lang="ts">
import type { MemoOut } from '~/client'
import { Check, Download } from '@element-plus/icons-vue'
import { useDebounceFn } from '@vueuse/core'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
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
 * document. It starts blank — a fresh meeting write-up — and a past meeting
 * is only loaded when explicitly selected: in the meeting selector, or via
 * a `?memo={sqid}` deep link from the project page's memo list. Every edit
 * auto-saves to the server (the only durable store — there are no local
 * drafts).
 *
 * Unsaved work is guarded at the boundaries instead: leaving the page,
 * switching meetings, or closing the tab with unsynced edits asks for
 * confirmation, and a confirmed discard loses them. Offline edits are
 * PATCHes queued in memory with retry/backoff — a closed laptop that
 * reopens on the same page commits them when connectivity returns.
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

/** Past meetings available in the meeting selector (newest first). */
const availableMemos = shallowRef<MemoOut[]>([])
/** The meeting currently loaded in the editor: 'new' or a memo sqid. */
const selectedMemoSqid = ref('new')

interface ClientRef { id: number, sqid: string, display_name: string }

const recentClients = ref<ClientRef[]>([])
const searchResults = ref<ClientRef[]>([])
const searching = ref(false)
const clientSearch = ref('')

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
    availableMemos.value = memosResult.data
    // The page starts blank: a fresh meeting write-up. Past meetings are
    // loaded only through the explicit meeting selector, or a deep link
    // from the project page's memo list.
    const wanted = route.query.memo
    if (typeof wanted === 'string' && wanted && !(await adoptFromList(wanted)))
      ElMessage.warning('The linked meeting could not be found — starting a fresh write-up.')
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

// --- leaving / switching with unsaved work -----------------------------------

/**
 * Confirmation guard: nothing is persisted locally, so discarding the
 * current editing context (navigating away, or switching meetings) with
 * unsynced edits needs an explicit decision. Resolves true when the user
 * chose to discard — what has already synced stays on the server.
 */
async function confirmDiscardUnsynced(): Promise<boolean> {
  const unsaved = engine.unsavedWorkParts()
  if (unsaved.length === 0)
    return true
  // Best effort: whatever lands while the dialog is open persists.
  void flushAllDirty()
  try {
    await ElMessageBox.confirm(
      `Changes to ${unsaved.join(' and ')} have not finished syncing to the server. Discard them? Unsynced edits will be lost.`,
      'Unsaved changes',
      {
        type: 'warning',
        confirmButtonText: 'Keep editing',
        cancelButtonText: 'Discard changes',
        distinguishCancelAndClose: true,
      },
    )
    return false // "Keep editing" → abort the discard
  }
  catch (action) {
    // Explicit "Discard changes" → proceed; dismissing the dialog → abort.
    return action === 'cancel'
  }
}

// --- meeting selector --------------------------------------------------------

function memoLabel(m: MemoOut): string {
  return m.meeting_date ? `${m.title} — ${formatDate(m.meeting_date)}` : m.title
}

/**
 * Adopt a listed memo as the session document and select it in the meeting
 * picker. Resolves false when the sqid is not in the loaded list (e.g. a
 * deep link to a memo that is no longer visible); network failures
 * mid-adopt throw. A failed adoption can leave partial state behind —
 * callers reset the session before carrying on.
 */
async function adoptFromList(sqid: string): Promise<boolean> {
  const target = availableMemos.value.find(m => m.sqid === sqid)
  if (!target)
    return false
  await engine.adoptServerMemo(target)
  selectedMemoSqid.value = sqid
  return true
}

/**
 * Switch the editor to another meeting (or a fresh one). The select keeps
 * its previous value unless the switch succeeds, so cancelling or a failed
 * load leaves the current document in place.
 */
async function onMeetingSelected(sqid: string) {
  if (sqid === selectedMemoSqid.value)
    return
  if (!(await confirmDiscardUnsynced()))
    return
  if (sqid === 'new') {
    resetEngine()
    selectedMemoSqid.value = 'new'
    return
  }
  try {
    if (!(await adoptFromList(sqid)))
      ElMessage.error('That meeting could not be found — reload the page.')
  }
  catch {
    // Partial adoption is cleaned up by the reset; the user can retry.
    resetEngine()
    selectedMemoSqid.value = 'new'
    ElMessage.error('Could not load that meeting — check your connection and try again.')
  }
}

// --- adding client case notes -----------------------------------------------

/** Search results, minus anyone already visible in the recents strip. */
const searchResultOptions = computed(() =>
  searchResults.value.filter(c => !recentClients.value.some(r => r.sqid === c.sqid)),
)

function isClientAdded(sqid: string) {
  return sections.some(s => s.clientSqid === sqid)
}

/**
 * Clicking a client tag adds their case note section; tags for clients
 * already written up are greyed and inert. A pick from the search results
 * also clears the search — the recents strip stays as a standing row.
 */
function onClientTagClick(client: ClientRef, fromSearch: boolean) {
  if (isClientAdded(client.sqid))
    return
  addSection(client, true)
  if (fromSearch) {
    clientSearch.value = ''
    searchResults.value = []
  }
}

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

// --- lifecycle -------------------------------------------------------------

function resetPage() {
  pageGeneration.value++
  resetEngine()
  searchResults.value = []
  clientSearch.value = ''
  projectName.value = ''
  selectedMemoSqid.value = 'new'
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
onBeforeRouteLeave(async () => confirmDiscardUnsynced())
onBeforeRouteUpdate(async () => confirmDiscardUnsynced())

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

    <!-- Meeting selector: the page starts blank (a fresh write-up); a past
         meeting is loaded only by explicit selection. -->
    <div v-if="availableMemos.length > 0" class="mb-4 flex flex-wrap items-center gap-3">
      <span class="text-sm">Meeting</span>
      <el-select
        :model-value="selectedMemoSqid"
        class="max-w-full w-96"
        @change="onMeetingSelected"
      >
        <el-option label="New meeting" value="new" />
        <el-option
          v-for="m in availableMemos"
          :key="m.sqid"
          :label="memoLabel(m)"
          :value="m.sqid"
        />
      </el-select>
    </div>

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
      />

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
      <div class="mb-3 text-sm font-medium">
        Add Case Note for:
      </div>
      <!-- Recent clients as one-click tags; clients already written up are
           greyed and inert. -->
      <div v-if="recentClients.length" class="flex flex-wrap gap-2">
        <el-tag
          v-for="c in recentClients"
          :key="c.sqid"
          size="large"
          :class="isClientAdded(c.sqid) ? 'client-tag--added' : 'client-tag'"
          :type="isClientAdded(c.sqid) ? 'info' : 'primary'"
          :effect="isClientAdded(c.sqid) ? 'plain' : 'light'"
          @click="onClientTagClick(c, false)"
        >
          <el-icon v-if="isClientAdded(c.sqid)" class="mr-1">
            <Check />
          </el-icon>
          {{ c.display_name }}
        </el-tag>
      </div>
      <el-text v-else size="small" type="info">
        None yet — search to add one.
      </el-text>

      <el-input
        v-model="clientSearch"
        class="mt-3"
        placeholder="Search all clients…"
        clearable
        @clear="runSearch('')"
        @input="runSearch"
      />

      <div
        v-if="searching || clientSearch.trim().length >= 2"
        class="mt-3 flex flex-wrap items-center gap-2"
      >
        <el-text v-if="searching" size="small" type="info">
          Searching…
        </el-text>
        <template v-else-if="searchResultOptions.length">
          <el-tag
            v-for="c in searchResultOptions"
            :key="c.sqid"
            size="large"
            :class="isClientAdded(c.sqid) ? 'client-tag--added' : 'client-tag'"
            :type="isClientAdded(c.sqid) ? 'info' : 'primary'"
            :effect="isClientAdded(c.sqid) ? 'plain' : 'light'"
            @click="onClientTagClick(c, true)"
          >
            <el-icon v-if="isClientAdded(c.sqid)" class="mr-1">
              <Check />
            </el-icon>
            {{ c.display_name }}
          </el-tag>
        </template>
        <el-text v-else size="small" type="info">
          {{ searchResults.length ? 'Already listed above.' : 'No matches found.' }}
        </el-text>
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

/* Clickable client tags in the "Add Case Note for:" card; clients already
   written up are greyed and inert. */
.client-tag {
  cursor: pointer;
}

.client-tag:hover {
  opacity: 0.8;
}

.client-tag--added {
  cursor: default;
}
</style>
