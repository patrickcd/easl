<script setup lang="ts">
import type { MemoOut } from '~/client'
import { Download } from '@element-plus/icons-vue'
import { useDebounceFn } from '@vueuse/core'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import {
  easlwebApiClientsSearchClients,
  easlwebApiMemosCreateMemo,
  easlwebApiMemosDeleteMemo,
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
import { formatDate, formatDateTime } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'
import { draftKeys, useDraftsStore } from '~/stores/drafts'
import { useUserStore } from '~/stores/user'

/**
 * Meeting Write Up page (issue #68).
 *
 * Staff write up hand-written field notes for one project as a cohesive
 * document: an optional Project Memo plus one CaseNote section per client.
 * Every section saves individually with auto-save, and every section mirrors
 * its unsaved work into the shared drafts store first — typed input must
 * never be lost, even offline or on a closed laptop (the one thing MS Word
 * does better).
 *
 * Save rules (see the issue):
 * - A section only reaches the server once it has content (non-whitespace;
 *   the memo is keyed on its title as identity anchor). No empty rows.
 * - Once a record exists it persists: clearing the text auto-saves the empty
 *   content but never deletes the record — deletion is the explicit,
 *   confirmed section deletion.
 * - PATCHes are idempotent and auto-retry with backoff / on reconnect.
 *   Failed creates are NOT auto-retried (a lost response is indistinguishable
 *   from a failed request) — they show "not saved — Retry".
 */

type SectionStatus = 'idle' | 'saving' | 'offline' | 'error'

interface FlushOptions {
  keepalive?: boolean
  /** Backoff timers and the `online` event never re-attempt creates —
   * that is reserved for user action (typing more, or Retry). */
  autoRetryOnly?: boolean
}

interface MemoDraft {
  title: string
  content: string
  meetingDate: string | null
  serverSqid: string | null
  baseUpdated: string | null
}

interface NoteDraft {
  content: string
  meetingDate: string | null
  serverSqid: string | null
  baseUpdated: string | null
  linkedMemoId: number | null
  clientSqid: string
  clientNumericId: number
  clientName: string
}

interface NoteSection {
  key: string
  clientSqid: string
  clientNumericId: number
  clientName: string
  content: string
  /** Frozen at creation from the page-level meeting date picker. */
  meetingDate: string | null
  serverSqid: string | null
  serverNumericId: number | null
  /** Content as last known on the server; null while never saved. */
  snapshot: string | null
  /** memo_id as last sent to the server (drives linking/unlinking). */
  linkedMemoId: number | null
  baseUpdated: string | null
  status: SectionStatus
  error: string
  restoredAt: string | null
  retryTimer: number | null
  retryDelay: number
  flushing: boolean
  flushAgain: boolean
  autofocus: boolean
}

const AUTO_SAVE_MS = 2000
const RETRY_BASE_MS = 2000
const RETRY_MAX_MS = 30000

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
const projectName = ref('')

const meetingDate = ref(todayISO())
const online = ref(navigator.onLine)

const recentClients = ref<Array<{ id: number, sqid: string, display_name: string }>>([])
const searchResults = ref<Array<{ id: number, sqid: string, display_name: string }>>([])
const searching = ref(false)
const selectedClientSqid = ref('')

const sections = reactive<NoteSection[]>([])

const memo = reactive({
  show: false,
  title: '',
  content: '',
  meetingDate: null as string | null,
  serverSqid: null as string | null,
  serverNumericId: null as number | null,
  /** Title/content as last known on the server; null while never saved. */
  snapshot: null as { title: string, content: string } | null,
  baseUpdated: null as string | null,
  status: 'idle' as SectionStatus,
  error: '',
  restoredAt: null as string | null,
  retryTimer: null as number | null,
  retryDelay: RETRY_BASE_MS,
  flushing: false,
  flushAgain: false,
})

const memoKey = computed(() => draftKeys.writeupMemo(projectId.value))
const reportUrl = computed(() =>
  memo.serverSqid ? `/api/memos/${memo.serverSqid}/export/` : undefined,
)

function todayISO(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}

// --- dirty tracking --------------------------------------------------------

const memoDirty = computed(() =>
  memo.snapshot == null
    ? memo.title.trim() !== '' // never saved: dirty once it has a title
    : memo.title !== memo.snapshot.title || memo.content !== memo.snapshot.content,
)

function noteDirty(s: NoteSection): boolean {
  return s.snapshot == null
    ? s.content.trim() !== ''
    : s.content !== s.snapshot || s.linkedMemoId !== (memo.serverNumericId ?? null)
}

// hey-api throws the parsed response body for HTTP errors (a plain object
// with `detail`); only fetch-level failures (offline, aborted) are Errors.
function isNetworkError(err: unknown): boolean {
  return err instanceof Error
}

// --- draft mirroring -------------------------------------------------------
// Mirrors run synchronously on every edit: closing the laptop lid right
// after typing must lose nothing, so nothing waits on the save debounce.

function mirrorMemoDraft() {
  if (memo.serverSqid === null && memo.title.trim() === '') {
    drafts.clear(memoKey.value)
    return
  }
  drafts.write<MemoDraft>(memoKey.value, {
    title: memo.title,
    content: memo.content,
    meetingDate: memo.meetingDate,
    serverSqid: memo.serverSqid,
    baseUpdated: memo.baseUpdated,
  })
}

function mirrorNoteDraft(s: NoteSection) {
  if (s.serverSqid === null && s.content.trim() === '') {
    drafts.clear(s.key)
    return
  }
  drafts.write<NoteDraft>(s.key, {
    content: s.content,
    meetingDate: s.meetingDate,
    serverSqid: s.serverSqid,
    baseUpdated: s.baseUpdated,
    linkedMemoId: s.linkedMemoId,
    clientSqid: s.clientSqid,
    clientNumericId: s.clientNumericId,
    clientName: s.clientName,
  })
}

// --- save engine -----------------------------------------------------------

const scheduleFlush = useDebounceFn(() => void flushAllDirty(), AUTO_SAVE_MS)

function flushAllDirty(opts: FlushOptions = {}): Promise<unknown> {
  const jobs: Promise<void>[] = []
  if (memo.show && (memoDirty.value || memo.status === 'offline'))
    jobs.push(flushMemo(opts))
  for (const s of sections) {
    if (noteDirty(s) || s.status === 'offline')
      jobs.push(flushNote(s, opts))
  }
  return Promise.all(jobs)
}

function flushAllSections(opts: FlushOptions = {}): Promise<unknown> {
  return Promise.all(sections.map(s => flushNote(s, opts)))
}

function onMemoTitleEdit(value: string) {
  memo.title = value
  mirrorMemoDraft()
  scheduleFlush()
}

function onMemoContentEdit(value: string) {
  memo.content = value
  mirrorMemoDraft()
  scheduleFlush()
}

function onNoteEdit(s: NoteSection, value: string) {
  s.content = value
  mirrorNoteDraft(s)
  scheduleFlush()
}

async function flushMemo(opts: FlushOptions = {}) {
  if (memo.flushing) {
    memo.flushAgain = true
    return
  }
  memo.flushing = true
  try {
    do {
      memo.flushAgain = false
      await flushMemoOnce(opts)
    } while (memo.flushAgain)
  }
  finally {
    memo.flushing = false
  }
}

async function flushMemoOnce(opts: FlushOptions) {
  const hasTitle = memo.title.trim() !== ''

  if (memo.serverSqid === null && !hasTitle) {
    // Nothing saved and no title: no record, no draft.
    drafts.clear(memoKey.value)
    memo.status = 'idle'
    memo.error = ''
    return
  }

  if (!memoDirty.value && memo.status !== 'offline') {
    // Fully synced — a resolved retry can leave a stale mirror behind.
    drafts.clear(memoKey.value)
    memo.status = 'idle'
    memo.error = ''
    return
  }

  mirrorMemoDraft()

  if (memo.serverSqid === null) {
    if (opts.autoRetryOnly)
      return
    memo.status = 'saving'
    try {
      const { data } = await easlwebApiMemosCreateMemo<true>({
        body: {
          project_id: projectId.value,
          title: memo.title,
          content: memo.content,
          meeting_date: memo.meetingDate,
        },
        keepalive: opts.keepalive,
        throwOnError: true,
      })
      memo.serverSqid = data.sqid
      memo.serverNumericId = data.id
      memo.snapshot = { title: data.title, content: data.content }
      memo.baseUpdated = data.updated_at ?? data.created_at
      drafts.clear(memoKey.value)
      memo.status = 'idle'
      memo.error = ''
      // Notes saved before the memo was added are linked to it afterwards.
      void flushAllSections({ autoRetryOnly: true })
    }
    catch (err) {
      memo.status = 'error'
      memo.error = extractErrorMessage(err)
    }
    return
  }

  memo.status = 'saving'
  try {
    const { data } = await easlwebApiMemosUpdateMemo<true>({
      path: { memo_id: memo.serverSqid },
      body: {
        title: memo.title,
        content: memo.content,
        meeting_date: memo.meetingDate,
      },
      keepalive: opts.keepalive,
      throwOnError: true,
    })
    memo.snapshot = { title: data.title, content: data.content }
    memo.baseUpdated = data.updated_at ?? data.created_at
    drafts.clear(memoKey.value)
    memo.status = 'idle'
    memo.error = ''
    memo.retryDelay = RETRY_BASE_MS
  }
  catch (err) {
    if (isNetworkError(err)) {
      memo.status = 'offline'
      memo.error = ''
      scheduleMemoRetry()
    }
    else {
      memo.status = 'error'
      memo.error = extractErrorMessage(err)
    }
  }
}

async function flushNote(s: NoteSection, opts: FlushOptions = {}) {
  if (s.flushing) {
    s.flushAgain = true
    return
  }
  s.flushing = true
  try {
    do {
      s.flushAgain = false
      await flushNoteOnce(s, opts)
    } while (s.flushAgain)
  }
  finally {
    s.flushing = false
  }
}

async function flushNoteOnce(s: NoteSection, opts: FlushOptions) {
  const hasContent = s.content.trim() !== ''

  if (s.serverSqid === null && !hasContent) {
    drafts.clear(s.key)
    s.status = 'idle'
    s.error = ''
    return
  }

  if (!noteDirty(s) && s.status !== 'offline') {
    drafts.clear(s.key)
    s.status = 'idle'
    s.error = ''
    return
  }

  mirrorNoteDraft(s)

  if (s.serverSqid === null) {
    if (opts.autoRetryOnly)
      return
    s.status = 'saving'
    try {
      const { data } = await easlwebApiNotesCreateNote<true>({
        body: {
          project_id: projectId.value,
          client_id: s.clientNumericId,
          memo_id: memo.serverNumericId,
          meeting_date: s.meetingDate,
          content: s.content,
        },
        keepalive: opts.keepalive,
        throwOnError: true,
      })
      s.serverSqid = data.sqid
      s.serverNumericId = data.id
      s.snapshot = data.content
      s.linkedMemoId = memo.serverNumericId
      s.baseUpdated = data.last_updated_at ?? data.timestamp
      drafts.clear(s.key)
      s.status = 'idle'
      s.error = ''
    }
    catch (err) {
      // Creates are never auto-retried: "not saved — Retry".
      s.status = 'error'
      s.error = extractErrorMessage(err)
    }
    return
  }

  s.status = 'saving'
  try {
    const { data } = await easlwebApiNotesUpdateNote<true>({
      path: { note_id: s.serverSqid },
      body: {
        project_id: projectId.value,
        client_id: s.clientNumericId,
        task_record_id: null,
        memo_id: memo.serverNumericId,
        meeting_date: s.meetingDate,
        content: s.content,
      },
      keepalive: opts.keepalive,
      throwOnError: true,
    })
    s.snapshot = data.content
    s.linkedMemoId = memo.serverNumericId
    s.baseUpdated = data.last_updated_at ?? data.timestamp
    drafts.clear(s.key)
    s.status = 'idle'
    s.error = ''
    s.retryDelay = RETRY_BASE_MS
  }
  catch (err) {
    if (isNetworkError(err)) {
      // PATCHes are idempotent: auto-retry with backoff and on reconnect.
      s.status = 'offline'
      s.error = ''
      scheduleNoteRetry(s)
    }
    else {
      s.status = 'error'
      s.error = extractErrorMessage(err)
    }
  }
}

function scheduleNoteRetry(s: NoteSection) {
  if (s.retryTimer !== null)
    return
  s.retryTimer = window.setTimeout(() => {
    s.retryTimer = null
    if (s.serverSqid !== null && noteDirty(s))
      void flushNote(s, { autoRetryOnly: true })
  }, s.retryDelay)
  s.retryDelay = Math.min(s.retryDelay * 2, RETRY_MAX_MS)
}

function scheduleMemoRetry() {
  if (memo.retryTimer !== null)
    return
  memo.retryTimer = window.setTimeout(() => {
    memo.retryTimer = null
    if (memo.serverSqid !== null && memoDirty.value)
      void flushMemo({ autoRetryOnly: true })
  }, memo.retryDelay)
  memo.retryDelay = Math.min(memo.retryDelay * 2, RETRY_MAX_MS)
}

function retryMemo() {
  void flushMemo()
}

function retrySection(s: NoteSection) {
  void flushNote(s)
}

// --- save-state indicator (four states + error) ----------------------------

interface StatusInfo {
  show: boolean
  tag: 'success' | 'warning' | 'info' | 'danger'
  text: string
}

const DEVICE_STATE: StatusInfo = {
  show: true,
  tag: 'info',
  text: 'Saved on this device — will sync when back online',
}

function memoStatus(): StatusInfo {
  if (memo.status === 'error')
    return { show: true, tag: 'danger', text: memo.error || 'Not saved' }
  if (memo.status === 'offline')
    return DEVICE_STATE
  if (memo.serverSqid === null) {
    return memoDirty.value
      ? { show: true, tag: 'warning', text: 'Unsaved changes' }
      : { show: false, tag: 'info', text: '' }
  }
  if (memo.title.trim() === '') {
    return {
      show: true,
      tag: 'warning',
      text: 'Empty record saved — delete this section to remove it',
    }
  }
  if (memoDirty.value || memo.status === 'saving') {
    if (!online.value)
      return DEVICE_STATE
    return {
      show: true,
      tag: 'warning',
      text: memo.status === 'saving' ? 'Saving…' : 'Unsaved changes',
    }
  }
  return { show: true, tag: 'success', text: 'Saved' }
}

function noteStatus(s: NoteSection): StatusInfo {
  if (s.status === 'error')
    return { show: true, tag: 'danger', text: s.error || 'Not saved' }
  if (s.status === 'offline')
    return DEVICE_STATE
  if (s.serverSqid === null) {
    return noteDirty(s)
      ? { show: true, tag: 'warning', text: 'Unsaved changes' }
      : { show: false, tag: 'info', text: '' } // new, never-saved: no indicator
  }
  if (s.content.trim() === '') {
    return {
      show: true,
      tag: 'warning',
      text: 'Empty record saved — delete this section to remove it',
    }
  }
  if (noteDirty(s) || s.status === 'saving') {
    if (!online.value)
      return DEVICE_STATE
    return {
      show: true,
      tag: 'warning',
      text: s.status === 'saving' ? 'Saving…' : 'Unsaved changes',
    }
  }
  return { show: true, tag: 'success', text: 'Saved' }
}

// --- loading & restore -----------------------------------------------------

function isServerNewer(serverUpdated: string | null, baseUpdated: string | null): boolean {
  if (serverUpdated === null)
    return false
  if (baseUpdated === null)
    return true
  return new Date(serverUpdated).getTime() > new Date(baseUpdated).getTime()
}

function adoptServerMemo(m: MemoOut) {
  memo.show = true
  memo.title = m.title
  memo.content = m.content
  memo.meetingDate = m.meeting_date ?? null
  memo.serverSqid = m.sqid
  memo.serverNumericId = m.id
  memo.snapshot = { title: m.title, content: m.content }
  memo.baseUpdated = m.updated_at ?? m.created_at
  memo.status = 'idle'
  memo.error = ''
  memo.restoredAt = null
}

function adoptMemoDraft(
  d: MemoDraft,
  savedAt: string,
  server: { id: number, sqid: string, title: string, content: string, updated: string } | null,
) {
  memo.show = true
  memo.title = d.title
  memo.content = d.content
  memo.meetingDate = d.meetingDate
  memo.serverSqid = server?.sqid ?? null
  memo.serverNumericId = server?.id ?? null
  memo.snapshot = server ? { title: server.title, content: server.content } : null
  memo.baseUpdated = server?.updated ?? d.baseUpdated
  memo.status = 'idle'
  memo.error = ''
  memo.restoredAt = savedAt
  if (d.meetingDate)
    meetingDate.value = d.meetingDate
}

function restoreMemo(memoList: MemoOut[]) {
  const draft = drafts.read<MemoDraft>(memoKey.value)
  if (!draft) {
    // Continue the project's newest memo, if any.
    if (memoList.length > 0)
      adoptServerMemo(memoList[0])
    return
  }
  const d = draft.data
  const server = d.serverSqid
    ? memoList.find(m => m.sqid === d.serverSqid)
    : undefined
  if (server && isServerNewer(server.updated_at ?? server.created_at, d.baseUpdated)) {
    drafts.clear(memoKey.value)
    ElMessage.info('The memo was updated elsewhere — its draft was discarded.')
    adoptServerMemo(server)
    return
  }
  if (server) {
    adoptMemoDraft(d, draft.savedAt, {
      id: server.id,
      sqid: server.sqid,
      title: server.title,
      content: server.content,
      updated: server.updated_at ?? server.created_at,
    })
  }
  else {
    // Never saved, or deleted elsewhere: the draft is all there is —
    // restore it as a new memo.
    adoptMemoDraft(d, draft.savedAt, null)
  }
}

function makeSection(
  client: { sqid: string, id: number, display_name: string },
  autofocus = false,
): NoteSection {
  return {
    key: draftKeys.writeupNote(projectId.value, client.sqid),
    clientSqid: client.sqid,
    clientNumericId: client.id,
    clientName: client.display_name,
    content: '',
    meetingDate: meetingDate.value,
    serverSqid: null,
    serverNumericId: null,
    snapshot: null,
    linkedMemoId: null,
    baseUpdated: null,
    status: 'idle',
    error: '',
    restoredAt: null,
    retryTimer: null,
    retryDelay: RETRY_BASE_MS,
    flushing: false,
    flushAgain: false,
    autofocus,
  }
}

async function restoreNoteDraft(key: string): Promise<boolean> {
  const draft = drafts.read<NoteDraft>(key)
  if (!draft)
    return false
  const d = draft.data
  const section: NoteSection = {
    ...makeSection({ sqid: d.clientSqid, id: d.clientNumericId, display_name: d.clientName }),
    content: d.content,
    meetingDate: d.meetingDate,
    linkedMemoId: d.linkedMemoId,
    restoredAt: draft.savedAt,
  }
  if (d.meetingDate)
    meetingDate.value = d.meetingDate

  if (d.serverSqid) {
    try {
      const { data: note } = await easlwebApiNotesGetNote<true>({
        path: { note_id: d.serverSqid },
        throwOnError: true,
      })
      const serverUpdated = note.last_updated_at ?? note.timestamp
      if (isServerNewer(serverUpdated, d.baseUpdated)) {
        // The server copy moved on since the draft started — discard it.
        drafts.clear(key)
        ElMessage.info(
          `The note for ${d.clientName} was updated elsewhere — its draft was discarded.`,
        )
        return false
      }
      section.serverSqid = note.sqid
      section.serverNumericId = note.id
      section.snapshot = note.content
      section.linkedMemoId = note.memo?.id ?? null
      section.baseUpdated = serverUpdated
    }
    catch (err) {
      if (isNetworkError(err)) {
        // Offline: cannot verify the server copy. Adopt the draft with a
        // matching snapshot so the restore never attempts a duplicate POST;
        // the next PATCH (edit or reconnect) reconciles.
        section.serverSqid = d.serverSqid
        section.snapshot = d.content
      }
      else {
        // The server record is gone (deleted elsewhere): the draft is all
        // that is left — restore it as a new note.
        section.snapshot = null
      }
    }
  }
  sections.push(section)
  return true
}

async function load() {
  loading.value = true
  loadError.value = ''
  const pid = projectId.value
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
    restoreMemo(memosResult.data)
    for (const key of drafts.writeUpKeys(pid)) {
      if (key !== memoKey.value)
        await restoreNoteDraft(key)
    }
    // Complete interrupted saves: existing records whose draft differs from
    // the server copy get their PATCH re-fired. Never-saved sections wait
    // for user activity (creates are never auto-retried).
    if (online.value) {
      if (memo.serverSqid !== null && memoDirty.value)
        void flushMemo({ autoRetryOnly: true })
      for (const s of sections) {
        if (s.serverSqid !== null && noteDirty(s))
          void flushNote(s, { autoRetryOnly: true })
      }
    }
  }
  catch (err) {
    loadError.value = extractErrorMessage(err)
  }
  finally {
    if (pid === projectId.value)
      loading.value = false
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
  sections.push(makeSection(client, true))
}

// --- memo / section actions ------------------------------------------------

function addMemo() {
  memo.show = true
  memo.title = ''
  memo.content = ''
  memo.meetingDate = meetingDate.value
  memo.serverSqid = null
  memo.serverNumericId = null
  memo.snapshot = null
  memo.baseUpdated = null
  memo.status = 'idle'
  memo.error = ''
  memo.restoredAt = null
}

async function deleteMemo() {
  try {
    await ElMessageBox.confirm(
      'Delete the project memo? Linked case notes are kept but become unlinked.',
      'Delete memo',
      { type: 'warning', confirmButtonText: 'Delete', cancelButtonText: 'Keep' },
    )
  }
  catch {
    return
  }
  if (memo.retryTimer !== null) {
    clearTimeout(memo.retryTimer)
    memo.retryTimer = null
  }
  if (memo.serverSqid !== null) {
    try {
      await easlwebApiMemosDeleteMemo<true>({
        path: { memo_id: memo.serverSqid },
        throwOnError: true,
      })
    }
    catch (err) {
      ElMessage.error(`Could not delete the memo: ${extractErrorMessage(err)}`)
      return
    }
  }
  drafts.clear(memoKey.value)
  memo.show = false
  memo.title = ''
  memo.content = ''
  memo.meetingDate = null
  memo.serverSqid = null
  memo.serverNumericId = null
  memo.snapshot = null
  memo.baseUpdated = null
  memo.status = 'idle'
  memo.error = ''
  memo.restoredAt = null
  // The server already unlinked the notes (SET_NULL); sections reconcile.
  void flushAllSections({ autoRetryOnly: true })
}

async function deleteSection(s: NoteSection) {
  if (s.serverSqid !== null) {
    try {
      await ElMessageBox.confirm(
        `Delete the saved case note for ${s.clientName}? This permanently removes it.`,
        'Delete section',
        { type: 'warning', confirmButtonText: 'Delete', cancelButtonText: 'Keep' },
      )
    }
    catch {
      return
    }
  }
  if (s.retryTimer !== null) {
    clearTimeout(s.retryTimer)
    s.retryTimer = null
  }
  if (s.serverSqid !== null) {
    try {
      await easlwebApiNotesDeleteNote<true>({
        path: { note_id: s.serverSqid },
        throwOnError: true,
      })
    }
    catch (err) {
      ElMessage.error(`Could not delete the note: ${extractErrorMessage(err)}`)
      return
    }
  }
  drafts.clear(s.key)
  sections.splice(sections.indexOf(s), 1)
}

// --- lifecycle: offline resilience -----------------------------------------

/** Synchronous local mirror — this is what survives a closed laptop lid. */
function flushAllLocal() {
  if (memo.show)
    mirrorMemoDraft()
  for (const s of sections) mirrorNoteDraft(s)
}

function flushInFlight(opts: FlushOptions) {
  flushAllLocal()
  void flushAllDirty(opts)
}

function onOnline() {
  online.value = true
  // PATCHes auto-retry on reconnect; failed creates wait for the user.
  if (memo.serverSqid !== null && (memoDirty.value || memo.status === 'offline'))
    void flushMemo({ autoRetryOnly: true })
  for (const s of sections) {
    if (s.serverSqid !== null && (noteDirty(s) || s.status === 'offline'))
      void flushNote(s, { autoRetryOnly: true })
  }
}

function onOffline() {
  online.value = false
}

function onPageHide() {
  flushInFlight({ keepalive: true })
}

function onVisibilityChange() {
  if (document.visibilityState === 'hidden')
    flushInFlight({ keepalive: true })
}

function cancelRetryTimers() {
  if (memo.retryTimer !== null)
    clearTimeout(memo.retryTimer)
  for (const s of sections) {
    if (s.retryTimer !== null)
      clearTimeout(s.retryTimer)
  }
}

function resetPage() {
  cancelRetryTimers()
  sections.splice(0, sections.length)
  memo.show = false
  memo.title = ''
  memo.content = ''
  memo.meetingDate = null
  memo.serverSqid = null
  memo.serverNumericId = null
  memo.snapshot = null
  memo.baseUpdated = null
  memo.status = 'idle'
  memo.error = ''
  memo.restoredAt = null
  memo.retryTimer = null
  memo.retryDelay = RETRY_BASE_MS
  meetingDate.value = todayISO()
  searchResults.value = []
  selectedClientSqid.value = ''
}

onMounted(() => {
  window.addEventListener('online', onOnline)
  window.addEventListener('offline', onOffline)
  window.addEventListener('pagehide', onPageHide)
  window.addEventListener('beforeunload', onBeforeUnload)
  document.addEventListener('visibilitychange', onVisibilityChange)
  void load()
})

function onBeforeUnload() {
  flushInFlight({ keepalive: true })
}

onBeforeUnmount(() => {
  window.removeEventListener('online', onOnline)
  window.removeEventListener('offline', onOffline)
  window.removeEventListener('pagehide', onPageHide)
  window.removeEventListener('beforeunload', onBeforeUnload)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  cancelRetryTimers()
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
      <el-button
        tag="a"
        :href="reportUrl"
        :disabled="!reportUrl"
        :icon="Download"
        type="primary"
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
    <p class="mb-4 text-sm text-gray-500">
      {{ projectName }} — write up meeting notes for the contracting body. Each
      section saves automatically as you type; nothing is lost if you go
      offline or close your laptop.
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
