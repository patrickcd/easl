import type { ComputedRef, Ref } from 'vue'
import type {
  easlwebApiMemosCreateMemo,
  easlwebApiMemosDeleteMemo,
  easlwebApiMemosGetMemo,
  easlwebApiMemosUpdateMemo,
  easlwebApiNotesCreateNote,
  easlwebApiNotesDeleteNote,
  easlwebApiNotesGetNote,
  easlwebApiNotesUpdateNote,
  MemoOut,
} from '~/client'
import type { useDraftsStore } from '~/stores/drafts'
import { useDebounceFn } from '@vueuse/core'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, reactive, ref } from 'vue'
import { extractErrorMessage } from '~/lib/api'
import { draftKeys } from '~/stores/drafts'

/**
 * Save engine for the Meeting Write Up page (issue #68; extracted from the
 * page into this composable in #77).
 *
 * Staff write up hand-written field notes for one project as a cohesive
 * document: an optional Project Memo plus one CaseNote section per client.
 * Every section saves individually with auto-save, and every section mirrors
 * its unsaved work into the shared drafts store first — typed input must
 * never be lost, even offline or on a closed laptop (the one thing MS Word
 * does better).
 *
 * Save rules (see the issues):
 * - A section only reaches the server once it has content (non-whitespace;
 *   the memo is keyed on its title as identity anchor). No empty rows.
 * - Once a record exists it persists: clearing the text auto-saves the empty
 *   content but never deletes the record — deletion is the explicit,
 *   confirmed section deletion.
 * - PATCHes are idempotent and auto-retry with backoff / on reconnect.
 *   Failed creates are NOT auto-retried (a lost response is indistinguishable
 *   from a failed request) — they show "not saved — Retry" and are excluded
 *   from every automatic flush until the user acts (Retry, or typing more).
 *
 * Everything the engine needs from the outside is injected — project id, page
 * generation, the drafts store, the generated API functions and the online
 * flag — so the state machine stays headless-testable: no router, no DOM.
 */

export type SectionStatus = 'idle' | 'saving' | 'offline' | 'error'

export interface FlushOptions {
  keepalive?: boolean
  /**
   * Backoff timers and the `online` event never re-attempt creates —
   * that is reserved for user action (typing more, or Retry).
   */
  autoRetryOnly?: boolean
}

export interface MemoDraft {
  title: string
  content: string
  meetingDate: string | null
  serverSqid: string | null
  baseUpdated: string | null
  /** A create attempt failed: the record's existence is uncertain. */
  createFailed: boolean
}

export interface NoteDraft {
  content: string
  meetingDate: string | null
  serverSqid: string | null
  baseUpdated: string | null
  linkedMemoId: number | null
  clientSqid: string
  clientNumericId: number
  clientName: string
  /** A create attempt failed: the record's existence is uncertain. */
  createFailed: boolean
}

export interface NoteSection {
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
  /** memo_id as last acknowledged by the server (drives linking). */
  linkedMemoId: number | null
  baseUpdated: string | null
  status: SectionStatus
  error: string
  restoredAt: string | null
  /**
   * Restored with its server identity but not yet re-verified (offline) —
   * reconciled on reconnect; shown as device-saved until then.
   */
  needsVerification: boolean
  /** A create attempt failed: excluded from automatic flushes. */
  createFailed: boolean
  /** Deletion in progress: block further saves. */
  deleting: boolean
  retryTimer: number | null
  retryDelay: number
  flushing: boolean
  flushAgain: boolean
  autofocus: boolean
}

export const AUTO_SAVE_MS = 2000
export const RETRY_BASE_MS = 2000
export const RETRY_MAX_MS = 30000

/**
 * The generated SDK functions the engine talks to — injected so tests can
 * substitute fakes (and the page stays the only coupling to `~/client`).
 */
export interface WriteUpApi {
  createMemo: typeof easlwebApiMemosCreateMemo
  updateMemo: typeof easlwebApiMemosUpdateMemo
  deleteMemo: typeof easlwebApiMemosDeleteMemo
  getMemo: typeof easlwebApiMemosGetMemo
  createNote: typeof easlwebApiNotesCreateNote
  updateNote: typeof easlwebApiNotesUpdateNote
  deleteNote: typeof easlwebApiNotesDeleteNote
  getNote: typeof easlwebApiNotesGetNote
}

export interface UseWriteUpEngineOptions {
  /** Numeric project id (the route param): scopes API calls and draft keys. */
  projectId: Ref<number> | ComputedRef<number>
  /**
   * Bumped by the page whenever it switches project; in-flight saves from
   * the old project must never apply their responses to the new state.
   */
  pageGeneration: Ref<number>
  drafts: ReturnType<typeof useDraftsStore>
  api: WriteUpApi
  online: Ref<boolean>
}

export function useWriteUpEngine(options: UseWriteUpEngineOptions) {
  const { projectId, pageGeneration, drafts, api, online } = options

  const meetingDate = ref(todayISO())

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
    needsVerification: false,
    createFailed: false,
    deleting: false,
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

  // Never saved: dirty once it has a title (its identity anchor) or body text
  // (preserved as a draft until the title names the memo).
  const memoDirty = computed(() =>
    memo.snapshot == null
      ? memo.title.trim() !== '' || memo.content.trim() !== ''
      : memo.title !== memo.snapshot.title || memo.content !== memo.snapshot.content,
  )

  function noteDirty(s: NoteSection): boolean {
    return s.snapshot == null
      ? s.content.trim() !== ''
      : s.content !== s.snapshot || s.linkedMemoId !== (memo.serverNumericId ?? null)
  }

  // hey-api throws the parsed response body for HTTP errors (a plain object
  // with `detail`, enriched with the status by the api.ts error interceptor);
  // only fetch-level failures (offline, aborted) are Error instances.
  function isNetworkError(err: unknown): boolean {
    return err instanceof Error
  }

  function errorStatus(err: unknown): number | null {
    if (err && typeof err === 'object' && 'status' in err) {
      const status = (err as { status?: unknown }).status
      if (typeof status === 'number')
        return status
    }
    return null
  }

  /**
   * Confirmed "record does not exist" — safe to recreate from a draft.
   * Anything else (500, lost body, session expired) is NOT: recreating would
   * risk duplicates, so those keep the record's identity as unverified.
   */
  function isRecordGone(err: unknown): boolean {
    return !isNetworkError(err) && errorStatus(err) === 404
  }

  // --- draft mirroring -------------------------------------------------------
  // Mirrors run synchronously on every edit: closing the laptop lid right
  // after typing must lose nothing, so nothing waits on the save debounce.

  function mirrorMemoDraft() {
    // A body typed before the title is still unsent text: keep the draft even
    // though no memo can be POSTed yet (the title is its identity anchor).
    if (memo.serverSqid === null && memo.title.trim() === '' && memo.content.trim() === '') {
      drafts.clear(memoKey.value)
      return
    }
    drafts.write<MemoDraft>(memoKey.value, {
      title: memo.title,
      content: memo.content,
      meetingDate: memo.meetingDate,
      serverSqid: memo.serverSqid,
      baseUpdated: memo.baseUpdated,
      createFailed: memo.createFailed,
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
      createFailed: s.createFailed,
    })
  }

  // --- save engine -----------------------------------------------------------

  const scheduleFlush = useDebounceFn(() => void flushAllDirty(), AUTO_SAVE_MS)

  function flushAllDirty(opts: FlushOptions = {}): Promise<unknown> {
    const jobs: Promise<void>[] = []
    if (memo.show && !memo.deleting && !memo.createFailed
      && (memoDirty.value || memo.status === 'offline')) {
      jobs.push(flushMemo(opts))
    }
    for (const s of sections) {
      if (!s.deleting && !s.createFailed && (noteDirty(s) || s.status === 'offline'))
        jobs.push(flushNote(s, opts))
    }
    return Promise.all(jobs)
  }

  function flushAllSections(opts: FlushOptions = {}): Promise<unknown> {
    return Promise.all(sections.map(s => flushNote(s, opts)))
  }

  function clearMemoCreateFailure() {
    if (memo.createFailed) {
      memo.createFailed = false
      memo.status = 'idle'
      memo.error = ''
    }
  }

  function onMemoTitleEdit(value: string) {
    memo.title = value
    clearMemoCreateFailure()
    mirrorMemoDraft()
    scheduleFlush()
  }

  function onMemoContentEdit(value: string) {
    memo.content = value
    clearMemoCreateFailure()
    mirrorMemoDraft()
    scheduleFlush()
  }

  function onNoteEdit(s: NoteSection, value: string) {
    s.content = value
    // Typing more is explicit user action: autosave resumes for this section.
    if (s.createFailed) {
      s.createFailed = false
      s.status = 'idle'
      s.error = ''
    }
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
    if (memo.deleting)
      return
    const gen = pageGeneration.value
    const hasTitle = memo.title.trim() !== ''

    if (memo.serverSqid === null && !hasTitle) {
      // No title: nothing can be POSTed yet. A body-only draft stays preserved
      // locally so typed text survives a close or reload.
      if (memo.content.trim() === '')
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
        const { data } = await api.createMemo<true>({
          body: {
            project_id: projectId.value,
            title: memo.title,
            content: memo.content,
            meeting_date: memo.meetingDate,
          },
          keepalive: opts.keepalive,
          throwOnError: true,
        })
        if (gen !== pageGeneration.value)
          return // the page moved to another project mid-save
        memo.serverSqid = data.sqid
        memo.serverNumericId = data.id
        memo.snapshot = { title: data.title, content: data.content }
        memo.baseUpdated = data.updated_at ?? data.created_at
        memo.createFailed = false
        memo.status = 'idle'
        memo.error = ''
        if (memoDirty.value)
          mirrorMemoDraft()
        else
          drafts.clear(memoKey.value)
        // Notes saved before the memo was added are linked to it afterwards.
        void flushAllSections({ autoRetryOnly: true })
      }
      catch (err) {
        if (gen !== pageGeneration.value)
          return
        // Creates are never auto-retried: "not saved — Retry".
        memo.createFailed = true
        memo.status = 'error'
        memo.error = extractErrorMessage(err)
        mirrorMemoDraft() // persist the uncertain-create flag with the draft
      }
      return
    }

    memo.status = 'saving'
    try {
      const { data } = await api.updateMemo<true>({
        path: { memo_id: memo.serverSqid },
        body: {
          title: memo.title,
          content: memo.content,
          meeting_date: memo.meetingDate,
        },
        keepalive: opts.keepalive,
        throwOnError: true,
      })
      if (gen !== pageGeneration.value)
        return
      memo.snapshot = { title: data.title, content: data.content }
      memo.baseUpdated = data.updated_at ?? data.created_at
      memo.status = 'idle'
      memo.error = ''
      memo.retryDelay = RETRY_BASE_MS
      if (memoDirty.value)
        mirrorMemoDraft() // edits made while the save was in flight
      else
        drafts.clear(memoKey.value)
    }
    catch (err) {
      if (gen !== pageGeneration.value)
        return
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
    if (s.deleting)
      return
    const gen = pageGeneration.value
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
        const { data } = await api.createNote<true>({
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
        if (gen !== pageGeneration.value)
          return
        s.serverSqid = data.sqid
        s.serverNumericId = data.id
        s.snapshot = data.content
        // The relationship the server acknowledged — not the current memo, so
        // a memo created mid-flight cannot mark an unlinked note as linked.
        s.linkedMemoId = data.memo?.id ?? null
        s.baseUpdated = data.last_updated_at ?? data.timestamp
        s.createFailed = false
        s.status = 'idle'
        s.error = ''
        if (noteDirty(s))
          mirrorNoteDraft(s) // edits made while the create was in flight
        else
          drafts.clear(s.key)
      }
      catch (err) {
        if (gen !== pageGeneration.value)
          return
        // Creates are never auto-retried: "not saved — Retry".
        s.createFailed = true
        s.status = 'error'
        s.error = extractErrorMessage(err)
        mirrorNoteDraft(s) // persist the uncertain-create flag with the draft
      }
      return
    }

    s.status = 'saving'
    try {
      const { data } = await api.updateNote<true>({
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
      if (gen !== pageGeneration.value)
        return
      s.snapshot = data.content
      s.linkedMemoId = data.memo?.id ?? null
      s.baseUpdated = data.last_updated_at ?? data.timestamp
      s.status = 'idle'
      s.error = ''
      s.retryDelay = RETRY_BASE_MS
      if (noteDirty(s))
        mirrorNoteDraft(s) // edits made while the save was in flight
      else
        drafts.clear(s.key)
    }
    catch (err) {
      if (gen !== pageGeneration.value)
        return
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
    // Explicit user action: the uncertain create may be attempted again.
    memo.createFailed = false
    void flushMemo()
  }

  function retrySection(s: NoteSection) {
    s.createFailed = false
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
    if (memo.status === 'offline' || memo.needsVerification)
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
    if (s.status === 'offline' || s.needsVerification)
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
    memo.needsVerification = false
    memo.createFailed = false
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
    memo.needsVerification = false
    memo.createFailed = false
    if (d.meetingDate)
      meetingDate.value = d.meetingDate
  }

  function restoreMemo(memoList: MemoOut[], serverAvailable: boolean) {
    const key = memoKey.value
    const draft = drafts.read<MemoDraft>(key)
    if (!draft) {
      // Continue the project's newest memo, if any.
      if (serverAvailable && memoList.length > 0)
        adoptServerMemo(memoList[0])
      return
    }
    const d = draft.data

    if (d.createFailed && d.serverSqid === null) {
      // An earlier create attempt failed: restore as "not saved — Retry"
      // rather than silently POSTing again.
      memo.show = true
      memo.title = d.title
      memo.content = d.content
      memo.meetingDate = d.meetingDate
      memo.serverSqid = null
      memo.serverNumericId = null
      memo.snapshot = null
      memo.baseUpdated = d.baseUpdated
      memo.status = 'error'
      memo.error = 'Not saved — check your connection, then retry'
      memo.restoredAt = draft.savedAt
      memo.needsVerification = false
      memo.createFailed = true
      if (d.meetingDate)
        meetingDate.value = d.meetingDate
      return
    }

    if (!serverAvailable) {
      // Cannot reach the server: adopt the draft without discarding its
      // identity. An existing record stays unverified (device state) until a
      // reconnect reconciles it, so no duplicate POST is attempted.
      adoptMemoDraft(d, draft.savedAt, null)
      if (d.serverSqid) {
        memo.serverSqid = d.serverSqid
        memo.snapshot = { title: d.title, content: d.content }
        memo.baseUpdated = d.baseUpdated
        memo.needsVerification = true
      }
      return
    }

    const server = d.serverSqid
      ? memoList.find(m => m.sqid === d.serverSqid)
      : undefined
    if (server && isServerNewer(server.updated_at ?? server.created_at, d.baseUpdated)) {
      drafts.clear(key)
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

  /**
   * Re-fetch the server copy of a restored-but-unverified record and
   * reconcile (called on reconnect).
   */
  async function verifyMemo() {
    if (memo.serverSqid === null || !memo.needsVerification)
      return
    const gen = pageGeneration.value
    try {
      const { data } = await api.getMemo<true>({
        path: { memo_id: memo.serverSqid },
        throwOnError: true,
      })
      if (gen !== pageGeneration.value)
        return
      memo.needsVerification = false
      const serverUpdated = data.updated_at ?? data.created_at
      if (isServerNewer(serverUpdated, memo.baseUpdated)) {
        drafts.clear(memoKey.value)
        ElMessage.info('The memo was updated elsewhere — its draft was discarded.')
        adoptServerMemo(data)
        return
      }
      memo.snapshot = { title: data.title, content: data.content }
      memo.baseUpdated = serverUpdated
      if (memoDirty.value)
        void flushMemo({ autoRetryOnly: true })
    }
    catch (err) {
      if (gen !== pageGeneration.value)
        return
      if (isRecordGone(err)) {
        // The record was deleted elsewhere: the draft is a new memo.
        memo.needsVerification = false
        memo.serverSqid = null
        memo.serverNumericId = null
        memo.snapshot = null
      }
      // Still unreachable — stays unverified; retried on the next reconnect.
    }
  }

  async function verifySection(s: NoteSection) {
    if (s.serverSqid === null || !s.needsVerification)
      return
    const gen = pageGeneration.value
    try {
      const { data } = await api.getNote<true>({
        path: { note_id: s.serverSqid },
        throwOnError: true,
      })
      if (gen !== pageGeneration.value)
        return
      s.needsVerification = false
      const serverUpdated = data.last_updated_at ?? data.timestamp
      if (isServerNewer(serverUpdated, s.baseUpdated)) {
        // The server copy moved on since the draft started — discard it.
        drafts.clear(s.key)
        s.content = data.content
        s.snapshot = data.content
        s.linkedMemoId = data.memo?.id ?? null
        s.baseUpdated = serverUpdated
        s.restoredAt = null
        s.status = 'idle'
        ElMessage.info(
          `The note for ${s.clientName} was updated elsewhere — its draft was discarded.`,
        )
        return
      }
      s.snapshot = data.content
      s.linkedMemoId = data.memo?.id ?? null
      s.baseUpdated = serverUpdated
      if (noteDirty(s))
        void flushNote(s, { autoRetryOnly: true })
    }
    catch (err) {
      if (gen !== pageGeneration.value)
        return
      if (isRecordGone(err)) {
        // The record was deleted elsewhere: the draft becomes a new note.
        s.needsVerification = false
        s.serverSqid = null
        s.serverNumericId = null
        s.snapshot = null
      }
      // Still unreachable — stays unverified; retried on the next reconnect.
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
      needsVerification: false,
      createFailed: false,
      deleting: false,
      retryTimer: null,
      retryDelay: RETRY_BASE_MS,
      flushing: false,
      flushAgain: false,
      autofocus,
    }
  }

  async function restoreNoteDraft(key: string, pid: number): Promise<boolean> {
    const draft = drafts.read<NoteDraft>(key)
    if (!draft)
      return false
    const d = draft.data
    const section: NoteSection = {
      ...makeSection({ sqid: d.clientSqid, id: d.clientNumericId, display_name: d.clientName }),
      key, // the draft's own (project-scoped) key, not the current route's
      content: d.content,
      meetingDate: d.meetingDate,
      linkedMemoId: d.linkedMemoId,
      restoredAt: draft.savedAt,
    }
    if (d.meetingDate)
      meetingDate.value = d.meetingDate

    if (d.createFailed && d.serverSqid === null) {
      // An earlier create attempt failed: restore as "not saved — Retry"
      // rather than silently POSTing again.
      section.status = 'error'
      section.error = 'Not saved — check your connection, then retry'
      section.createFailed = true
      sections.push(section)
      return true
    }

    if (d.serverSqid) {
      try {
        const { data: note } = await api.getNote<true>({
          path: { note_id: d.serverSqid },
          throwOnError: true,
        })
        if (pid !== projectId.value)
          return false // the page moved to another project mid-restore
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
        if (pid !== projectId.value)
          return false
        if (isRecordGone(err)) {
          // Confirmed deleted elsewhere: the draft is all that is left —
          // restore it as a new note.
          section.snapshot = null
        }
        else {
          // Network or server trouble: keep the record's identity, mark it
          // unverified (device state) and reconcile on reconnect — never
          // silently recreate, which could produce a duplicate.
          section.serverSqid = d.serverSqid
          section.snapshot = d.content
          // The draft's baseUpdated is what the reconcile compares against:
          // without it the server would always count as "newer" and the
          // draft would be discarded even when it never moved on.
          section.baseUpdated = d.baseUpdated
          section.needsVerification = true
        }
      }
    }
    sections.push(section)
    return true
  }

  /**
   * Restore every note draft belonging to this project (the memo key is
   * handled by restoreMemo).
   */
  async function restoreNoteDrafts(pid: number) {
    for (const key of drafts.writeUpKeys(pid)) {
      if (key === memoKey.value)
        continue
      await restoreNoteDraft(key, pid)
    }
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
    memo.needsVerification = false
    memo.createFailed = false
  }

  function addSection(
    client: { sqid: string, id: number, display_name: string },
    autofocus = false,
  ) {
    sections.push(makeSection(client, autofocus))
  }

  /**
   * Only offered once everything visible is saved: the previous memo and its
   * linked notes stay untouched on the server, and a fresh session begins.
   */
  const canStartNewWriteUp = computed(() =>
    memo.serverSqid !== null
    && memo.status === 'idle'
    && !memoDirty.value
    && !sections.some(s => s.serverSqid === null || noteDirty(s) || s.status !== 'idle'),
  )

  function startNewWriteUp() {
    drafts.clear(memoKey.value)
    for (const s of sections) {
      if (s.retryTimer !== null) {
        clearTimeout(s.retryTimer)
        s.retryTimer = null
      }
      // Saved sections: the draft mirrors server content and is redundant.
      drafts.clear(s.key)
    }
    sections.splice(0, sections.length)
    // Reset the picker first: addMemo() stamps the new memo with it, and the
    // new meeting must not inherit the previous write-up's date.
    meetingDate.value = todayISO()
    addMemo()
  }

  async function waitForFlush(state: { flushing: boolean }) {
    while (state.flushing)
      await new Promise(resolve => setTimeout(resolve, 25))
  }

  async function deleteMemo() {
    memo.deleting = true
    try {
      // Serialize with an in-flight save so the deletion applies to the final
      // server state instead of racing it.
      await waitForFlush(memo)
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
          await api.deleteMemo<true>({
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
      memo.needsVerification = false
      memo.createFailed = false
      // The server already unlinked the notes (SET_NULL); sections reconcile.
      void flushAllSections({ autoRetryOnly: true })
    }
    finally {
      memo.deleting = false
    }
  }

  async function deleteSection(s: NoteSection) {
    s.deleting = true
    try {
      // Serialize with an in-flight save: a pending create must land (and then
      // be deleted) instead of surviving its removed section as an orphan.
      await waitForFlush(s)
      if (s.serverSqid !== null || s.createFailed) {
        // Saved, or a create whose outcome is uncertain (the record may exist
        // even though the client never learned its id — without server-side
        // idempotency keys it cannot be found and deleted from here).
        const message = s.createFailed && s.serverSqid === null
          ? `Delete the section for ${s.clientName}? It was never confirmed saved — if it reached the server despite the error, it will remain visible in the notes list.`
          : `Delete the case note for ${s.clientName}? Any saved copy is permanently removed.`
        try {
          await ElMessageBox.confirm(
            message,
            'Delete section',
            { type: 'warning', confirmButtonText: 'Delete', cancelButtonText: 'Keep' },
          )
        }
        catch {
          return
        }
      }
      if (s.serverSqid !== null) {
        try {
          await api.deleteNote<true>({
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
    finally {
      s.deleting = false
    }
  }

  const downloadingReport = ref(false)

  async function downloadReport() {
    if (!reportUrl.value || downloadingReport.value)
      return
    downloadingReport.value = true
    try {
      // The report is generated from server state: push queued saves out first
      // so it reflects what the user sees, not the last debounce tick.
      flushAllLocal()
      try {
        await flushAllDirty()
      }
      catch {
        // Failures are surfaced per section; handled just below.
      }
      // Unsaved work includes sections still offline or unverified after the
      // flush attempt — their text is not on the server yet either.
      const failed = memo.status === 'error' || memo.status === 'offline' || memo.needsVerification
        || sections.some(s => s.status === 'error' || s.status === 'offline' || s.needsVerification)
      if (failed) {
        try {
          await ElMessageBox.confirm(
            'Some sections are not saved on the server yet. The report may be missing the latest text.',
            'Report may be out of date',
            { type: 'warning', confirmButtonText: 'Download anyway', cancelButtonText: 'Go back' },
          )
        }
        catch {
          return
        }
      }
      window.location.assign(reportUrl.value)
    }
    finally {
      downloadingReport.value = false
    }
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

  /**
   * Reconcile after load(): unverified restores are re-fetched and
   * interrupted saves completed — but only when the server is reachable.
   * Never-saved sections wait for user activity (creates are never
   * auto-retried).
   */
  function reconcileAfterLoad() {
    if (!online.value)
      return
    if (memo.needsVerification)
      void verifyMemo()
    else if (memo.serverSqid !== null && memoDirty.value)
      void flushMemo({ autoRetryOnly: true })
    for (const s of sections) {
      if (s.needsVerification)
        void verifySection(s)
      else if (s.serverSqid !== null && noteDirty(s))
        void flushNote(s, { autoRetryOnly: true })
    }
  }

  /**
   * Reconcile on reconnect: unverified restores first, then idempotent
   * PATCHes. Failed creates wait for the user.
   */
  function reconcileOnReconnect() {
    if (memo.needsVerification)
      void verifyMemo()
    else if (memo.serverSqid !== null && (memoDirty.value || memo.status === 'offline'))
      void flushMemo({ autoRetryOnly: true })
    for (const s of sections) {
      if (s.needsVerification)
        void verifySection(s)
      else if (s.serverSqid !== null && (noteDirty(s) || s.status === 'offline'))
        void flushNote(s, { autoRetryOnly: true })
    }
  }

  function onOnline() {
    online.value = true
    reconcileOnReconnect()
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

  function onBeforeUnload() {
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

  /**
   * The engine's share of the page reset when the route switches project.
   * The page bumps its own generation counter first and resets its own UI
   * state around this call.
   */
  function reset() {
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
    memo.needsVerification = false
    memo.createFailed = false
    memo.deleting = false
    memo.retryTimer = null
    memo.retryDelay = RETRY_BASE_MS
    meetingDate.value = todayISO()
  }

  return {
    // state
    memo,
    sections,
    meetingDate,
    memoDirty,
    noteDirty,
    memoStatus,
    noteStatus,
    // edits
    onMemoTitleEdit,
    onMemoContentEdit,
    onNoteEdit,
    addMemo,
    addSection,
    // save flow
    scheduleFlush,
    flushAllDirty,
    flushAllSections,
    flushMemo,
    flushNote,
    retryMemo,
    retrySection,
    flushAllLocal,
    flushInFlight,
    // restore & reconcile
    restoreMemo,
    restoreNoteDrafts,
    reconcileAfterLoad,
    reconcileOnReconnect,
    // section lifecycle
    canStartNewWriteUp,
    startNewWriteUp,
    deleteMemo,
    deleteSection,
    // report
    reportUrl,
    downloadingReport,
    downloadReport,
    // event handlers (wired by the page)
    onOnline,
    onOffline,
    onPageHide,
    onVisibilityChange,
    onBeforeUnload,
    // page reset
    reset,
  }
}

export type WriteUpEngine = ReturnType<typeof useWriteUpEngine>
