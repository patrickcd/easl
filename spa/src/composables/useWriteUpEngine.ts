import type { ComputedRef, Ref } from 'vue'
import type {
  CaseNoteOut,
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
import { useDebounceFn } from '@vueuse/core'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, reactive, ref } from 'vue'
import { formatDate } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'

/**
 * Save engine for the Meeting Write Up page.
 *
 * The Write Up page is the edit/update view for a Memo: the memo is the
 * meeting record (the anchor), and each linked CaseNote is a section of the
 * same document. The page assembles them into one cohesive view; this engine
 * keeps that view in sync with the server.
 *
 * Model rules:
 * - Every session has exactly one memo. It is created automatically once
 *   anything is typed anywhere (memo or any client section) — the anchor
 *   must exist so the cohesive view can always be reassembled on reload.
 *   The title falls back to "Meeting write-up — {date}" when the user has
 *   not named it; the body may stay empty.
 * - Sections created on this page always belong to the session memo (the
 *   engine creates the memo before its notes, and re-links any note that
 *   landed before the memo did).
 * - Pure in-memory: there are no local drafts. Unsaved work is guarded at
 *   the boundaries (route leave / tab close) instead of persisted; the
 *   server is the only durable store.
 *
 * Save rules:
 * - A section only reaches the server once it has content (non-whitespace).
 *   No empty rows. Once a record exists it persists: clearing the text
 *   auto-saves the empty content but never deletes the record — deletion is
 *   the explicit, confirmed section deletion.
 * - PATCHes are idempotent and auto-retry with backoff / on reconnect.
 *   Failed creates are NOT auto-retried (a lost response is indistinguishable
 *   from a failed request) — they show "not saved — Retry" and are excluded
 *   from every automatic flush until the user acts (Retry, or typing more).
 *
 * Everything the engine needs from the outside is injected — project id,
 * page generation, the generated API functions and the online flag — so the
 * state machine stays headless-testable: no router, no DOM.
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

export interface NoteSection {
  key: string
  clientSqid: string
  clientNumericId: number
  clientName: string
  content: string
  serverSqid: string | null
  serverNumericId: number | null
  /** Content and meeting date as last acknowledged by the server. */
  snapshot: { content: string, meetingDate: string | null } | null
  /** memo_id as last acknowledged by the server (drives linking). */
  linkedMemoId: number | null
  status: SectionStatus
  error: string
  /** A create attempt failed: the record's existence is uncertain. */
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
  /** Numeric project id (the route param): scopes API calls and keys. */
  projectId: Ref<number> | ComputedRef<number>
  /**
   * Bumped by the page whenever it switches project; in-flight saves from
   * the old project must never apply their responses to the new state.
   */
  pageGeneration: Ref<number>
  api: WriteUpApi
  online: Ref<boolean>
}

export function useWriteUpEngine(options: UseWriteUpEngineOptions) {
  const { projectId, pageGeneration, api, online } = options

  const sections = reactive<NoteSection[]>([])

  // The memo's meeting date IS the meeting date: the page's date picker
  // binds to memo.meetingDate, and every section PATCH carries it.
  const memo = reactive({
    title: '',
    content: '',
    meetingDate: todayISO(),
    serverSqid: null as string | null,
    serverNumericId: null as number | null,
    /** Title/content/date as last known on the server; null while never saved. */
    snapshot: null as { title: string, content: string, meetingDate: string | null } | null,
    status: 'idle' as SectionStatus,
    error: '',
    createFailed: false,
    deleting: false,
    retryTimer: null as number | null,
    retryDelay: RETRY_BASE_MS,
    flushing: false,
    flushAgain: false,
  })

  const reportUrl = computed(() =>
    memo.serverSqid ? `/api/memos/${memo.serverSqid}/export/` : undefined,
  )

  function todayISO(): string {
    const now = new Date()
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  }

  /**
   * The memo title as it is sent to the server: the user's title, or the
   * date-based fallback that keeps every write-up anchored (a blank title
   * still names the meeting).
   */
  const autoTitle = computed(() => `Meeting write-up — ${formatDate(memo.meetingDate)}`)

  function effectiveTitle(): string {
    const title = memo.title.trim()
    return title !== '' ? title : autoTitle.value
  }

  // --- dirty tracking --------------------------------------------------------

  /**
   * True once the user changes the meeting date in this session. A loaded
   * note may legitimately carry a date that differs from the memo's (legacy
   * data) — that mismatch is not unsaved work until the user re-dates the
   * meeting, at which point every section re-syncs to the new date.
   */
  const meetingDateTouched = ref(false)

  /** Anything typed anywhere in the session anchors the memo. */
  const sessionStarted = computed(() =>
    memo.title.trim() !== ''
    || memo.content.trim() !== ''
    || sections.some(s => s.content.trim() !== ''),
  )

  const memoDirty = computed(() => {
    if (memo.snapshot === null)
      return sessionStarted.value
    return effectiveTitle() !== memo.snapshot.title
      || memo.content !== memo.snapshot.content
      || memo.meetingDate !== memo.snapshot.meetingDate
  })

  function noteDirty(s: NoteSection): boolean {
    if (s.snapshot === null)
      return s.content.trim() !== ''
    return s.content !== s.snapshot.content
      || (meetingDateTouched.value && memo.meetingDate !== s.snapshot.meetingDate)
      || s.linkedMemoId !== (memo.serverNumericId ?? null)
  }

  // hey-api throws the parsed response body for HTTP errors (a plain object
  // with `detail`, enriched with the status by the api.ts error interceptor);
  // only fetch-level failures (offline, aborted) are Error instances.
  function isNetworkError(err: unknown): boolean {
    return err instanceof Error
  }

  // --- save engine -----------------------------------------------------------

  const scheduleFlush = useDebounceFn(() => void flushAllDirty(), AUTO_SAVE_MS)

  /**
   * Flush every unsaved change. The memo goes first when it does not exist
   * yet: it is the anchor, and notes created after it land already carry its
   * id. Everything else flushes in parallel.
   */
  async function flushAllDirty(opts: FlushOptions = {}): Promise<unknown> {
    const memoNeedsFlush = !memo.deleting && !memo.createFailed
      && (memoDirty.value || memo.status === 'offline')
    if (memo.serverSqid === null && memoNeedsFlush)
      await flushMemo(opts) // anchor first; failure falls through to the sections
    const jobs: Promise<unknown>[] = []
    if (memo.serverSqid !== null && memoNeedsFlush)
      jobs.push(flushMemo(opts))
    for (const s of sections) {
      if (s.deleting || s.createFailed)
        continue
      if (!noteDirty(s) && s.status !== 'offline')
        continue
      jobs.push(flushNote(s, opts))
    }
    return Promise.all(jobs)
  }

  function flushAllSections(opts: FlushOptions = {}): Promise<unknown> {
    return Promise.all(sections.map((s) => {
      if (s.deleting || s.createFailed)
        return Promise.resolve()
      if (!noteDirty(s) && s.status !== 'offline')
        return Promise.resolve()
      return flushNote(s, opts)
    }))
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
    scheduleFlush()
  }

  function onMemoContentEdit(value: string) {
    memo.content = value
    clearMemoCreateFailure()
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
    scheduleFlush()
  }

  /**
   * The date picker changed: the memo and every saved section now differ
   * from their snapshots and need a flush.
   */
  function onMeetingDateChange() {
    meetingDateTouched.value = true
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
    if (memo.deleting || (memo.createFailed && memo.serverSqid === null))
      return
    const gen = pageGeneration.value

    if (!memoDirty.value && memo.status !== 'offline') {
      memo.status = 'idle'
      memo.error = ''
      return
    }

    // Creates are never auto-retried: backoff timers and reconnect events
    // must not attempt one.
    if (memo.serverSqid === null && opts.autoRetryOnly)
      return

    memo.status = 'saving'

    if (memo.serverSqid === null) {
      try {
        const { data } = await api.createMemo<true>({
          body: {
            project_id: projectId.value,
            title: effectiveTitle(),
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
        memo.snapshot = {
          title: data.title,
          content: data.content,
          meetingDate: data.meeting_date ?? memo.meetingDate,
        }
        memo.createFailed = false
        memo.status = 'idle'
        memo.error = ''
        // Sections saved before the memo existed are unlinked: PATCH them
        // so they join the meeting (idempotent).
        void flushAllSections({ autoRetryOnly: true })
      }
      catch (err) {
        if (gen !== pageGeneration.value)
          return
        // Creates are never auto-retried: "not saved — Retry".
        memo.createFailed = true
        memo.status = 'error'
        memo.error = extractErrorMessage(err)
      }
      return
    }

    try {
      const { data } = await api.updateMemo<true>({
        path: { memo_id: memo.serverSqid },
        body: {
          title: effectiveTitle(),
          content: memo.content,
          meeting_date: memo.meetingDate,
        },
        keepalive: opts.keepalive,
        throwOnError: true,
      })
      if (gen !== pageGeneration.value)
        return
      memo.snapshot = {
        title: data.title,
        content: data.content,
        meetingDate: data.meeting_date ?? memo.meetingDate,
      }
      memo.status = 'idle'
      memo.error = ''
      memo.retryDelay = RETRY_BASE_MS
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
    if (s.deleting || (s.createFailed && s.serverSqid === null))
      return
    const gen = pageGeneration.value
    const hasContent = s.content.trim() !== ''

    if (s.serverSqid === null && !hasContent) {
      // No content: nothing to create. No empty rows.
      s.status = 'idle'
      s.error = ''
      return
    }

    if (!noteDirty(s) && s.status !== 'offline') {
      s.status = 'idle'
      s.error = ''
      return
    }

    // Creates are never auto-retried.
    if (s.serverSqid === null && opts.autoRetryOnly)
      return

    s.status = 'saving'

    if (s.serverSqid === null) {
      try {
        const { data } = await api.createNote<true>({
          body: {
            project_id: projectId.value,
            client_id: s.clientNumericId,
            memo_id: memo.serverNumericId,
            meeting_date: memo.meetingDate,
            content: s.content,
          },
          keepalive: opts.keepalive,
          throwOnError: true,
        })
        if (gen !== pageGeneration.value)
          return // the page moved to another project mid-save
        s.serverSqid = data.sqid
        s.serverNumericId = data.id
        s.snapshot = {
          content: data.content,
          meetingDate: data.meeting_date ?? memo.meetingDate,
        }
        s.linkedMemoId = data.memo?.id ?? null
        s.createFailed = false
        s.status = 'idle'
        s.error = ''
      }
      catch (err) {
        if (gen !== pageGeneration.value)
          return
        // Creates are never auto-retried: "not saved — Retry".
        s.createFailed = true
        s.status = 'error'
        s.error = extractErrorMessage(err)
      }
      return
    }

    try {
      const { data } = await api.updateNote<true>({
        path: { note_id: s.serverSqid },
        body: {
          project_id: projectId.value,
          client_id: s.clientNumericId,
          task_record_id: null,
          memo_id: memo.serverNumericId,
          meeting_date: memo.meetingDate,
          content: s.content,
        },
        keepalive: opts.keepalive,
        throwOnError: true,
      })
      if (gen !== pageGeneration.value)
        return
      s.snapshot = {
        content: data.content,
        meetingDate: data.meeting_date ?? memo.meetingDate,
      }
      s.linkedMemoId = data.memo?.id ?? null
      s.status = 'idle'
      s.error = ''
      s.retryDelay = RETRY_BASE_MS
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

  // --- save-state indicator (four states) ------------------------------------

  interface StatusInfo {
    show: boolean
    tag: 'success' | 'warning' | 'info' | 'danger'
    text: string
  }

  /** Nothing is stored on the device: offline edits live only in memory. */
  const OFFLINE_STATE: StatusInfo = {
    show: true,
    tag: 'info',
    text: 'Offline — edits are queued and will sync when you reconnect',
  }

  function memoStatus(): StatusInfo {
    if (memo.status === 'error')
      return { show: true, tag: 'danger', text: memo.error || 'Not saved' }
    if (memo.status === 'offline')
      return OFFLINE_STATE
    if (memo.serverSqid === null) {
      return memoDirty.value
        ? { show: true, tag: 'warning', text: 'Unsaved' }
        : { show: false, tag: 'info', text: '' }
    }
    if (memoDirty.value || memo.status === 'saving') {
      if (!online.value)
        return OFFLINE_STATE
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
      return OFFLINE_STATE
    if (s.serverSqid === null) {
      return noteDirty(s)
        ? { show: true, tag: 'warning', text: 'Unsaved' }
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
        return OFFLINE_STATE
      return {
        show: true,
        tag: 'warning',
        text: s.status === 'saving' ? 'Saving…' : 'Unsaved changes',
      }
    }
    return { show: true, tag: 'success', text: 'Saved' }
  }

  // --- loading ----------------------------------------------------------------

  function sectionFromNote(note: CaseNoteOut): NoteSection | null {
    // Sections are client-facing: a memo-linked note without a client cannot
    // be edited here (the PATCH needs a client_id) — it stays on the note's
    // own page.
    if (note.client == null)
      return null
    return {
      key: `server:${note.sqid}`,
      clientSqid: note.client.sqid,
      clientNumericId: note.client.id,
      clientName: note.client.display_name,
      content: note.content,
      serverSqid: note.sqid,
      serverNumericId: note.id,
      // The note's own date anchors the snapshot: nothing is PATCHed until
      // the user actually changes the meeting date or text.
      snapshot: {
        content: note.content,
        meetingDate: note.meeting_date ?? memo.meetingDate,
      },
      linkedMemoId: note.memo?.id ?? null,
      status: 'idle',
      error: '',
      createFailed: false,
      deleting: false,
      retryTimer: null,
      retryDelay: RETRY_BASE_MS,
      flushing: false,
      flushAgain: false,
      autofocus: false,
    }
  }

  /**
   * Adopt the project's newest memo as the session document and load its
   * linked case notes as editable sections. Throws when the server becomes
   * unreachable mid-load — the page surfaces a retry.
   */
  async function adoptServerState(memoList: MemoOut[]): Promise<void> {
    const gen = pageGeneration.value
    const newest = memoList[0]
    if (!newest)
      return
    memo.title = newest.title
    memo.content = newest.content
    memo.meetingDate = newest.meeting_date ?? todayISO()
    memo.serverSqid = newest.sqid
    memo.serverNumericId = newest.id
    memo.snapshot = {
      title: newest.title,
      content: newest.content,
      meetingDate: newest.meeting_date ?? memo.meetingDate,
    }
    memo.status = 'idle'
    memo.error = ''
    memo.createFailed = false
    for (const ref of newest.case_notes ?? []) {
      const { data: note } = await api.getNote<true>({
        path: { note_id: ref.sqid },
        throwOnError: true,
      })
      if (gen !== pageGeneration.value)
        return // the page moved to another project mid-load
      const section = sectionFromNote(note)
      if (section)
        sections.push(section)
    }
  }

  // --- section lifecycle ------------------------------------------------------

  function makeSection(
    client: { sqid: string, id: number, display_name: string },
    autofocus = false,
  ): NoteSection {
    return {
      key: `client:${client.sqid}`,
      clientSqid: client.sqid,
      clientNumericId: client.id,
      clientName: client.display_name,
      content: '',
      serverSqid: null,
      serverNumericId: null,
      snapshot: null,
      linkedMemoId: null,
      status: 'idle',
      error: '',
      createFailed: false,
      deleting: false,
      retryTimer: null,
      retryDelay: RETRY_BASE_MS,
      flushing: false,
      flushAgain: false,
      autofocus,
    }
  }

  function addSection(
    client: { sqid: string, id: number, display_name: string },
    autofocus = false,
  ) {
    if (sections.some(s => s.clientSqid === client.sqid))
      return
    sections.push(makeSection(client, autofocus))
  }

  /**
   * Only offered once everything is saved: the current memo and its linked
   * notes stay untouched on the server, and a fresh session begins. An
   * added-but-empty section (nothing typed) does not block — it holds no
   * work.
   */
  const canStartNewMeeting = computed(() =>
    memo.serverSqid !== null
    && memo.status === 'idle'
    && !memoDirty.value
    && !sections.some(s => noteDirty(s) || s.status !== 'idle'),
  )

  function startNewMeeting() {
    if (!canStartNewMeeting.value)
      return
    resetSession()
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
          'Delete this meeting write-up? The memo is permanently removed. Its case notes are kept and stay on each client\'s page, but will no longer be grouped as one meeting.',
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
      // The session is the memo's edit view: deleting the memo dissolves the
      // view. The notes' records survive (SET_NULL) on the clients' pages.
      resetSession()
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
      sections.splice(sections.indexOf(s), 1)
    }
    finally {
      s.deleting = false
    }
  }

  // --- guards (route leave / tab close) ---------------------------------------

  /** True while any part of the document has not finished syncing. */
  function hasUnsavedWork(): boolean {
    return memoDirty.value
      || memo.createFailed
      || memo.status !== 'idle'
      || sections.some(s => noteDirty(s) || s.createFailed || s.status !== 'idle')
  }

  /**
   * Human-readable list of what is unsaved, for the leave guard — e.g.
   * ["the project memo", "2 case notes"]. Empty when everything is synced.
   */
  function unsavedWorkParts(): string[] {
    const parts: string[] = []
    if (memoDirty.value || memo.createFailed || memo.status !== 'idle')
      parts.push('the project memo')
    const noteCount = sections.filter(
      s => noteDirty(s) || s.createFailed || s.status !== 'idle',
    ).length
    if (noteCount > 0)
      parts.push(`${noteCount} case note${noteCount === 1 ? '' : 's'}`)
    return parts
  }

  // --- report -----------------------------------------------------------------

  const downloadingReport = ref(false)

  async function downloadReport() {
    if (!reportUrl.value || downloadingReport.value)
      return
    downloadingReport.value = true
    try {
      // The report is generated from server state: push queued saves out first
      // so it reflects what the user sees, not the last debounce tick.
      try {
        await flushAllDirty()
      }
      catch {
        // Failures are surfaced per section; handled just below.
      }
      // Unsaved work includes sections still offline or in error after the
      // flush attempt — their text is not on the server yet either.
      const failed = memo.status === 'error' || memo.status === 'offline'
        || sections.some(s => s.status === 'error' || s.status === 'offline')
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

  /**
   * Best-effort flush for pagehide / visibilitychange / beforeunload:
   * PATCHes (and first-time creates) are sent with keepalive so a tab that
   * is closing gets one chance to land its text. Failed creates with an
   * uncertain outcome are excluded (see FlushOptions).
   */
  function flushInFlight(opts: FlushOptions) {
    void flushAllDirty(opts)
  }

  /**
   * Reconcile on reconnect: idempotent PATCHes flush automatically. Failed
   * creates wait for the user (a lost response cannot be distinguished from
   * a failed request without server-side idempotency keys).
   */
  function reconcileOnReconnect() {
    if (memo.serverSqid !== null && (memoDirty.value || memo.status === 'offline'))
      void flushMemo({ autoRetryOnly: true })
    for (const s of sections) {
      if (s.serverSqid !== null && (noteDirty(s) || s.status === 'offline'))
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
   * Reset to a fresh session: blank memo (next autosave re-anchors it with
   * the fallback title), no sections. Used by "New meeting", after deleting
   * the memo, and by the page when the route switches project.
   */
  function resetSession() {
    cancelRetryTimers()
    meetingDateTouched.value = false
    sections.splice(0, sections.length)
    memo.title = ''
    memo.content = ''
    memo.meetingDate = todayISO()
    memo.serverSqid = null
    memo.serverNumericId = null
    memo.snapshot = null
    memo.status = 'idle'
    memo.error = ''
    memo.createFailed = false
    memo.deleting = false
    memo.retryTimer = null
    memo.retryDelay = RETRY_BASE_MS
    memo.flushing = false
    memo.flushAgain = false
  }

  return {
    // state
    memo,
    sections,
    autoTitle,
    memoDirty,
    noteDirty,
    memoStatus,
    noteStatus,
    // edits
    onMemoTitleEdit,
    onMemoContentEdit,
    onNoteEdit,
    onMeetingDateChange,
    addSection,
    // load
    adoptServerState,
    // save flow
    scheduleFlush,
    flushAllDirty,
    flushAllSections,
    flushMemo,
    flushNote,
    retryMemo,
    retrySection,
    flushInFlight,
    reconcileOnReconnect,
    // session lifecycle
    canStartNewMeeting,
    startNewMeeting,
    deleteMemo,
    deleteSection,
    // guards
    hasUnsavedWork,
    unsavedWorkParts,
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
    reset: resetSession,
  }
}

export type WriteUpEngine = ReturnType<typeof useWriteUpEngine>
