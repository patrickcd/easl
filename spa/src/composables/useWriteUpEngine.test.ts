import type { WriteUpApi } from './useWriteUpEngine'
import type { MemoOut } from '~/client'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { draftKeys, useDraftsStore } from '../stores/drafts'
import { useUserStore } from '../stores/user'
import {
  AUTO_SAVE_MS,
  RETRY_BASE_MS,
  RETRY_MAX_MS,
  useWriteUpEngine,
} from './useWriteUpEngine'

// The engine only touches element-plus for toasts/confirm dialogs — stubbed
// so tests observe when they fire without rendering anything.
const ep = vi.hoisted(() => ({
  messageInfo: vi.fn(),
  messageError: vi.fn(),
  confirm: vi.fn(),
}))
vi.mock('element-plus', () => ({
  ElMessage: { info: ep.messageInfo, error: ep.messageError },
  ElMessageBox: { confirm: ep.confirm },
}))

/**
 * Headless tests for the Write Up save engine (issue #77).
 *
 * They pin the TECHNICAL guarantees only — typed input is never lost, no
 * unintended rows are created, PATCHes are idempotent, uncertain creates
 * never auto-retry. The deferred business rules (memo visibility while
 * drafting, deletion semantics, two memos per meeting) are deliberately not
 * covered here until EASL confirms them — same rule as the BDD scenarios.
 */

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (err: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function memoResponse(overrides: Record<string, unknown> = {}) {
  return {
    data: {
      id: 11,
      sqid: 'memo-sq',
      title: 'Monthly meeting',
      content: 'Memo body',
      meeting_date: null,
      created_at: '2026-12-22T09:00:00Z',
      updated_at: '2026-12-22T09:00:00Z',
      ...overrides,
    },
  }
}

function noteResponse(overrides: Record<string, unknown> = {}) {
  return {
    data: {
      id: 21,
      sqid: 'note-sq',
      content: 'Note text',
      timestamp: '2026-12-22T09:00:00Z',
      last_updated_at: '2026-12-22T09:00:00Z',
      memo: null,
      ...overrides,
    },
  }
}

const CLIENT_A = { sqid: 'sq-a', id: 101, display_name: 'Alice' }
const CLIENT_B = { sqid: 'sq-b', id: 102, display_name: 'Bob' }

const MEMO_KEY = draftKeys.writeupMemo(1)
const NOTE_KEY_A = draftKeys.writeupNote(1, 'sq-a')

async function setup({ online = true }: { online?: boolean } = {}) {
  vi.useFakeTimers()
  localStorage.clear()
  setActivePinia(createPinia())
  const userStore = useUserStore()
  userStore.user = { username: 'amy' } as never
  await nextTick()
  const drafts = useDraftsStore()
  const projectId = ref(1)
  const pageGeneration = ref(0)
  const onlineRef = ref(online)
  const api = {
    createMemo: vi.fn(),
    updateMemo: vi.fn(),
    deleteMemo: vi.fn(),
    getMemo: vi.fn(),
    createNote: vi.fn(),
    updateNote: vi.fn(),
    deleteNote: vi.fn(),
    getNote: vi.fn(),
  }
  // Sensible defaults; individual tests override with mockRejectedValue(Once)
  // or their own deferred promises.
  api.createMemo.mockResolvedValue(memoResponse())
  api.updateMemo.mockResolvedValue(memoResponse())
  api.deleteMemo.mockResolvedValue({ data: null })
  api.getMemo.mockResolvedValue(memoResponse())
  api.createNote.mockResolvedValue(noteResponse())
  api.updateNote.mockResolvedValue(noteResponse())
  api.deleteNote.mockResolvedValue({ data: null })
  api.getNote.mockResolvedValue(noteResponse())

  const engine = useWriteUpEngine({
    projectId,
    pageGeneration,
    drafts,
    api: api as unknown as WriteUpApi,
    online: onlineRef,
  })
  return { engine, api, drafts, projectId, pageGeneration, online: onlineRef }
}

function seedMemoDraft(draft: Record<string, unknown>) {
  const drafts = useDraftsStore()
  drafts.write(MEMO_KEY, draft)
}

function seedNoteDraft(draft: Record<string, unknown>) {
  const drafts = useDraftsStore()
  drafts.write(NOTE_KEY_A, draft)
}

beforeEach(() => {
  ep.confirm.mockResolvedValue(undefined)
})

afterEach(() => {
  vi.useRealTimers()
  vi.clearAllMocks()
})

describe('dirty tracking & create rules (no empty rows)', () => {
  it('never POSTs a note whose content is whitespace-only', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, '   ')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createNote).not.toHaveBeenCalled()
    expect(engine.noteDirty(s)).toBe(false)
  })

  it('keeps a body-only memo as a local draft and never POSTs it (title is the identity anchor)', async () => {
    const { engine, api, drafts } = await setup()
    engine.addMemo()

    engine.onMemoContentEdit('body typed before any title')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).not.toHaveBeenCalled()
    // The typed body survives locally even though nothing was sent.
    expect(drafts.read<{ content: string }>(MEMO_KEY)?.data.content).toBe('body typed before any title')
    expect(engine.memoStatus().text).toBe('Unsaved changes')
  })

  it('creates the memo once a non-empty title exists, then PATCHes further edits', async () => {
    const { engine, api } = await setup()
    engine.addMemo()

    engine.onMemoTitleEdit('Monthly meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).toHaveBeenCalledTimes(1)
    expect(api.createMemo).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ title: 'Monthly meeting', content: '' }),
    }))

    engine.onMemoContentEdit('now with a body')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).toHaveBeenCalledTimes(1) // no second create
    expect(api.updateMemo).toHaveBeenCalledWith(expect.objectContaining({
      path: { memo_id: 'memo-sq' },
      body: expect.objectContaining({ content: 'now with a body' }),
    }))
  })

  it('creates a note once, then PATCHes further edits', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, 'hello')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createNote).toHaveBeenCalledTimes(1)
    expect(api.createNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ client_id: 101, content: 'hello' }),
    }))

    engine.onNoteEdit(s, 'hello world')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createNote).toHaveBeenCalledTimes(1) // no second create
    expect(api.updateNote).toHaveBeenCalledWith(expect.objectContaining({
      path: { note_id: 'note-sq' },
      body: expect.objectContaining({ content: 'hello world' }),
    }))
  })

  it('debounces the autosave by AUTO_SAVE_MS', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, 'text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS - 1)
    expect(api.createNote).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(api.createNote).toHaveBeenCalledTimes(1)
  })
})

describe('records persist (clearing never deletes)', () => {
  it('patches empty content when text is cleared and never calls delete', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, 'Note text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(s.serverSqid).toBe('note-sq')

    engine.onNoteEdit(s, '')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.updateNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ content: '' }),
    }))
    expect(api.deleteNote).not.toHaveBeenCalled()
    expect(engine.noteStatus(s).text).toBe('Empty record saved — delete this section to remove it')
  })
})

describe('createFailed lifecycle (uncertain creates never auto-retry)', () => {
  it('excludes a failed create from every automatic flush until the user acts', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    api.createNote.mockRejectedValueOnce(new Error('offline'))

    engine.onNoteEdit(s, 'text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createNote).toHaveBeenCalledTimes(1)
    expect(s.status).toBe('error')
    expect(s.createFailed).toBe(true)
    expect(s.error).toBe('offline')

    // Debounce tick: not re-attempted.
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS * 10)
    expect(api.createNote).toHaveBeenCalledTimes(1)

    // Pagehide / route-leave flush: not re-attempted.
    engine.flushInFlight({ keepalive: true })
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createNote).toHaveBeenCalledTimes(1)

    // Another section's edits trigger a flush: still not re-attempted.
    engine.addSection(CLIENT_B)
    engine.onNoteEdit(engine.sections[1], 'Bob text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createNote).toHaveBeenCalledTimes(2) // only Bob's create
    expect(api.createNote.mock.calls[1][0]).toMatchObject({ body: { client_id: 102 } })

    // Typing more is explicit user action: autosave resumes.
    engine.onNoteEdit(s, 'text and more')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createNote).toHaveBeenCalledTimes(3)
    expect(api.createNote.mock.calls[2][0]).toMatchObject({ body: { content: 'text and more' } })
  })

  it('restores a failed note create from its draft as "not saved — Retry"', async () => {
    const { engine, api, drafts } = await setup()
    seedNoteDraft({
      content: 'unsent text',
      meetingDate: null,
      serverSqid: null,
      baseUpdated: null,
      linkedMemoId: null,
      clientSqid: 'sq-a',
      clientNumericId: 101,
      clientName: 'Alice',
      createFailed: true,
    })

    expect(await engine.restoreNoteDrafts(1)).toBeUndefined()
    expect(engine.sections).toHaveLength(1)
    const s = engine.sections[0]
    expect(s.status).toBe('error')
    expect(s.error).toBe('Not saved — check your connection, then retry')
    expect(s.createFailed).toBe(true)
    expect(drafts.read(NOTE_KEY_A)).not.toBeNull() // draft kept

    // Loading with the server reachable must not silently POST it again.
    engine.reconcileAfterLoad()
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createNote).not.toHaveBeenCalled()

    // Retry (explicit user action) may attempt the create.
    engine.retrySection(s)
    await vi.advanceTimersByTimeAsync(0)
    expect(api.createNote).toHaveBeenCalledTimes(1)
    expect(s.status).toBe('idle')
  })

  it('restores a failed memo create as "not saved — Retry" and only Retry re-attempts it', async () => {
    const { engine, api } = await setup()
    seedMemoDraft({
      title: 'Monthly meeting',
      content: 'unsent body',
      meetingDate: null,
      serverSqid: null,
      baseUpdated: null,
      createFailed: true,
    })

    engine.restoreMemo([], true)
    expect(engine.memo.status).toBe('error')
    expect(engine.memo.createFailed).toBe(true)
    expect(engine.memo.error).toBe('Not saved — check your connection, then retry')

    engine.reconcileAfterLoad()
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createMemo).not.toHaveBeenCalled()

    engine.retryMemo()
    await vi.advanceTimersByTimeAsync(0)
    expect(api.createMemo).toHaveBeenCalledTimes(1)
    expect(engine.memo.status).toBe('idle')
  })
})

describe('idempotent PATCH retries: backoff and reconnect', () => {
  async function savedNote({ engine, api }: Pick<Awaited<ReturnType<typeof setup>>, 'engine' | 'api'>) {
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    engine.onNoteEdit(s, 'Note text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(s.serverSqid).toBe('note-sq')
    api.updateNote.mockClear()
    return s
  }

  it('retries a failed PATCH with exponential backoff capped at RETRY_MAX_MS', async () => {
    const { engine, api } = await setup()
    const s = await savedNote({ engine, api })
    api.updateNote.mockRejectedValue(new Error('offline'))

    engine.onNoteEdit(s, 'edit 1')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.updateNote).toHaveBeenCalledTimes(1)
    expect(s.status).toBe('offline')

    await vi.advanceTimersByTimeAsync(RETRY_BASE_MS)
    expect(api.updateNote).toHaveBeenCalledTimes(2)
    expect(s.retryDelay).toBe(RETRY_BASE_MS * 4)

    await vi.advanceTimersByTimeAsync(RETRY_BASE_MS * 2)
    expect(api.updateNote).toHaveBeenCalledTimes(3)
    expect(s.retryDelay).toBe(RETRY_BASE_MS * 8)

    await vi.advanceTimersByTimeAsync(RETRY_BASE_MS * 8)
    expect(api.updateNote).toHaveBeenCalledTimes(4)
    expect(s.retryDelay).toBe(RETRY_MAX_MS)
  })

  it('eventually succeeds and resets the backoff', async () => {
    const { engine, api } = await setup()
    const s = await savedNote({ engine, api })
    api.updateNote.mockRejectedValueOnce(new Error('offline'))

    engine.onNoteEdit(s, 'edit 1')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(s.status).toBe('offline')

    await vi.advanceTimersByTimeAsync(RETRY_BASE_MS)
    expect(api.updateNote).toHaveBeenCalledTimes(2)
    expect(s.status).toBe('idle')
    expect(s.retryDelay).toBe(RETRY_BASE_MS) // reset after success
  })

  it('retries the PATCH immediately on the reconnect event', async () => {
    const { engine, api } = await setup()
    const s = await savedNote({ engine, api })
    api.updateNote.mockRejectedValueOnce(new Error('offline'))

    engine.onNoteEdit(s, 'edit 1')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(s.status).toBe('offline')

    api.updateNote.mockResolvedValue(noteResponse({ content: 'edit 1' }))
    engine.onOnline() // sets online + reconciles
    await vi.advanceTimersByTimeAsync(0)

    expect(api.updateNote).toHaveBeenCalledTimes(2)
    expect(s.status).toBe('idle')
  })
})

describe('restore & reconcile', () => {
  it('discards a memo draft when the server copy moved on (conflict)', async () => {
    const { engine, drafts } = await setup()
    seedMemoDraft({
      title: 'Draft title',
      content: 'Draft body',
      meetingDate: null,
      serverSqid: 'memo-sq',
      baseUpdated: '2026-12-22T09:00:00Z',
      createFailed: false,
    })

    engine.restoreMemo(
      [memoResponse({ updated_at: '2026-12-22T11:00:00Z' }).data as unknown as MemoOut],
      true,
    )

    expect(drafts.read(MEMO_KEY)).toBeNull() // draft discarded
    expect(ep.messageInfo).toHaveBeenCalledWith(
      'The memo was updated elsewhere — its draft was discarded.',
    )
    expect(engine.memo.title).toBe('Monthly meeting') // server copy adopted
    expect(engine.memo.restoredAt).toBeNull()
  })

  it('restores offline with server identity unverified, then reconciles on reconnect', async () => {
    const { engine, api } = await setup({ online: false })
    seedMemoDraft({
      title: 'Draft title',
      content: 'Draft body',
      meetingDate: null,
      serverSqid: 'memo-sq',
      baseUpdated: '2026-12-22T09:00:00Z',
      createFailed: false,
    })

    engine.restoreMemo([], false)
    expect(engine.memo.needsVerification).toBe(true)
    expect(engine.memo.serverSqid).toBe('memo-sq')
    // No duplicate POST while unverified.
    expect(api.createMemo).not.toHaveBeenCalled()

    // Server has not moved on: keep the draft, verify the identity.
    api.getMemo.mockResolvedValue(memoResponse({ updated_at: '2026-12-22T09:00:00Z', content: 'Draft body' }))
    engine.onOnline()
    await vi.advanceTimersByTimeAsync(0)

    expect(api.getMemo).toHaveBeenCalledTimes(1)
    expect(engine.memo.needsVerification).toBe(false)
    expect(engine.memo.serverSqid).toBe('memo-sq')
  })

  it('recreates a note from its draft only after a confirmed 404', async () => {
    const { engine, api, drafts } = await setup()
    seedNoteDraft({
      content: 'Draft text',
      meetingDate: null,
      serverSqid: 'note-sq',
      baseUpdated: '2026-12-22T09:00:00Z',
      linkedMemoId: null,
      clientSqid: 'sq-a',
      clientNumericId: 101,
      clientName: 'Alice',
      createFailed: false,
    })
    api.getNote.mockRejectedValue({ status: 404, detail: 'Not found' })

    await engine.restoreNoteDrafts(1)
    expect(engine.sections).toHaveLength(1)
    const s = engine.sections[0]
    // Confirmed deleted elsewhere: the draft becomes a new note.
    expect(s.serverSqid).toBeNull()
    expect(s.snapshot).toBeNull()
    expect(drafts.read(NOTE_KEY_A)).not.toBeNull()

    await engine.flushAllDirty()
    expect(api.createNote).toHaveBeenCalledTimes(1)
    expect(api.createNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ content: 'Draft text' }),
    }))
  })

  it('never recreates on a non-404 restore failure; reconciles the identity instead', async () => {
    const { engine, api } = await setup()
    seedNoteDraft({
      content: 'Draft text',
      meetingDate: null,
      serverSqid: 'note-sq',
      baseUpdated: '2026-12-22T09:00:00Z',
      linkedMemoId: null,
      clientSqid: 'sq-a',
      clientNumericId: 101,
      clientName: 'Alice',
      createFailed: false,
    })
    api.getNote.mockRejectedValue(new Error('fetch failed'))

    await engine.restoreNoteDrafts(1)
    const s = engine.sections[0]
    expect(s.needsVerification).toBe(true)
    expect(s.serverSqid).toBe('note-sq') // identity kept — no duplicate POST

    // Automatic flushes must not attempt a create for the unverified record.
    await engine.flushAllDirty()
    expect(api.createNote).not.toHaveBeenCalled()

    // On reconnect the record is re-fetched; the server has NOT moved on, and
    // the draft differs from the server copy, so the edit PATCHes.
    api.getNote.mockResolvedValue(noteResponse({ content: 'Server text' }))
    engine.onOnline()
    await vi.advanceTimersByTimeAsync(0)

    // One failed attempt during restore + one reconnect verification.
    expect(api.getNote).toHaveBeenCalledTimes(2)
    expect(s.needsVerification).toBe(false)
    expect(api.updateNote).toHaveBeenCalledTimes(1)
    expect(api.updateNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ content: 'Draft text' }),
    }))
  })

  it('discards a note draft on reconnect when the server copy moved on', async () => {
    const { engine, api, drafts } = await setup()
    seedNoteDraft({
      content: 'Draft text',
      meetingDate: null,
      serverSqid: 'note-sq',
      baseUpdated: '2026-12-22T09:00:00Z',
      linkedMemoId: null,
      clientSqid: 'sq-a',
      clientNumericId: 101,
      clientName: 'Alice',
      createFailed: false,
    })
    api.getNote.mockRejectedValueOnce(new Error('fetch failed'))
    await engine.restoreNoteDrafts(1)
    expect(engine.sections[0].needsVerification).toBe(true)

    api.getNote.mockResolvedValue(noteResponse({
      content: 'Server text',
      last_updated_at: '2026-12-22T12:00:00Z',
    }))
    engine.onOnline()
    await vi.advanceTimersByTimeAsync(0)

    expect(drafts.read(NOTE_KEY_A)).toBeNull()
    expect(ep.messageInfo).toHaveBeenCalledWith(
      'The note for Alice was updated elsewhere — its draft was discarded.',
    )
    expect(engine.sections[0].content).toBe('Server text')
  })
})

describe('generation guards (route switch mid-save)', () => {
  it('does not apply a resolved create to the new project after a page switch', async () => {
    const { engine, api, projectId, pageGeneration } = await setup()
    const pending = deferred()
    api.createNote.mockReturnValue(pending.promise as never)

    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    engine.onNoteEdit(s, 'text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createNote).toHaveBeenCalledTimes(1)

    // The page switches project (resetPage bumps generation, resets state).
    projectId.value = 2
    pageGeneration.value++

    pending.resolve(noteResponse())
    await vi.advanceTimersByTimeAsync(1)

    expect(s.serverSqid).toBeNull()
    expect(s.serverNumericId).toBeNull()
    expect(s.snapshot).toBeNull()
  })

  it('does not apply a resolved PATCH to the new project after a page switch', async () => {
    const { engine, api, projectId, pageGeneration } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    engine.onNoteEdit(s, 'Note text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    const pending = deferred()
    api.updateNote.mockReturnValue(pending.promise as never)
    engine.onNoteEdit(s, 'edit')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    projectId.value = 2
    pageGeneration.value++
    pending.resolve(noteResponse({ content: 'edit' }))
    await vi.advanceTimersByTimeAsync(1)

    expect(s.snapshot).toBe('Note text') // old snapshot kept
  })
})

describe('deletion serialization', () => {
  it('lets a pending create land before deleting it (no orphaned record)', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    const pending = deferred()
    api.createNote.mockReturnValue(pending.promise as never)
    engine.onNoteEdit(s, 'text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS) // flush starts, create in flight

    const deleting = engine.deleteSection(s)
    await vi.advanceTimersByTimeAsync(25) // one waitForFlush poll: still flushing
    pending.resolve(noteResponse())
    await vi.advanceTimersByTimeAsync(100) // create lands, poll exits, confirm shown
    await deleting

    expect(ep.confirm).toHaveBeenCalled()
    expect(api.deleteNote).toHaveBeenCalledWith(expect.objectContaining({
      path: { note_id: 'note-sq' }, // deleted by its real (landed) sqid
    }))
    expect(engine.sections).not.toContain(s)
  })
})

describe('report download gating', () => {
  function stubLocationAssign() {
    const assign = vi.fn()
    vi.stubGlobal('location', { assign })
    return assign
  }

  it('flushes queued saves, then downloads without a warning when everything is saved', async () => {
    const { engine, api } = await setup()
    const assign = stubLocationAssign()

    engine.addMemo()
    engine.onMemoTitleEdit('Monthly meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    engine.addSection(CLIENT_A)
    engine.onNoteEdit(engine.sections[0], 'Note text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    api.createNote.mockClear()

    await engine.downloadReport()

    // Queued saves were pushed out first...
    expect(api.updateNote).toHaveBeenCalled()
    expect(ep.confirm).not.toHaveBeenCalled()
    expect(assign).toHaveBeenCalledWith('/api/memos/memo-sq/export/')
  })

  it('warns before downloading while a section is unsaved, and can be cancelled', async () => {
    const { engine, api } = await setup()
    const assign = stubLocationAssign()

    engine.addMemo()
    engine.onMemoTitleEdit('Monthly meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    // A section whose PATCH failed: its text is not on the server.
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    engine.onNoteEdit(s, 'Note text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    api.updateNote.mockRejectedValue(new Error('offline'))
    engine.onNoteEdit(s, 'more text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(s.status).toBe('offline')

    ep.confirm.mockRejectedValueOnce(new Error('cancelled')) // user goes back
    await engine.downloadReport()
    expect(ep.confirm).toHaveBeenCalledWith(
      'Some sections are not saved on the server yet. The report may be missing the latest text.',
      'Report may be out of date',
      expect.objectContaining({ type: 'warning' }),
    )

    // User goes back: nothing downloads.
    expect(assign).not.toHaveBeenCalled()

    // User downloads anyway.
    ep.confirm.mockResolvedValueOnce(undefined)
    await engine.downloadReport()
    expect(assign).toHaveBeenCalledWith('/api/memos/memo-sq/export/')
  })
})

describe('draft mirroring', () => {
  it('mirrors synchronously on every edit, before any debounce fires', async () => {
    const { engine, drafts } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, 'typed')
    // No timer advance at all — the mirror must already be there.
    expect(drafts.read<{ content: string }>(NOTE_KEY_A)?.data.content).toBe('typed')
  })

  it('re-mirrors edits made while a memo save was in flight after the response', async () => {
    const { engine, api, drafts } = await setup()
    engine.addMemo()
    engine.onMemoTitleEdit('Monthly meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS) // memo created

    const pending = deferred()
    api.updateMemo.mockReturnValueOnce(pending.promise as never)
    engine.onMemoContentEdit('v2')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS) // PATCH in flight
    expect(api.updateMemo).toHaveBeenCalledTimes(1)

    engine.onMemoContentEdit('v3') // typed while the save was in flight
    pending.resolve(memoResponse({ content: 'v2' }))
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    // The response must not clobber the newer local text: the draft still
    // holds v3, and a follow-up PATCH carries it to the server.
    expect(drafts.read<{ content: string }>(MEMO_KEY)?.data.content).toBe('v3')
    expect(api.updateMemo).toHaveBeenCalledTimes(2)
    expect(api.updateMemo.mock.calls[1][0]).toMatchObject({ body: { content: 'v3' } })
  })
})
