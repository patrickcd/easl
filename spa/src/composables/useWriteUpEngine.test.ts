import type { WriteUpApi } from './useWriteUpEngine'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { formatDate } from '~/lib/activity'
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
 * Headless tests for the Write Up save engine.
 *
 * The Write Up page is the edit/update view for a Memo: the memo is the
 * meeting anchor, sections are its linked case notes, and the server is the
 * only durable store (there are no local drafts — unsaved work is guarded at
 * the boundaries instead). These tests pin the technical guarantees: the
 * memo anchors every session, typed text reaches the server (autosave,
 * backoff, reconnect), no unintended rows are created, uncertain creates
 * never auto-retry, and the guard helpers describe what is unsaved.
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
      case_notes: [],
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
      meeting_date: null,
      memo: { id: 11, sqid: 'memo-sq', title: 'Monthly meeting' },
      client: { id: 101, sqid: 'sq-a', display_name: 'Alice' },
      ...overrides,
    },
  }
}

const NOTE_REF = { id: 21, sqid: 'note-sq', timestamp: '2026-12-22T09:00:00Z' }

const CLIENT_A = { sqid: 'sq-a', id: 101, display_name: 'Alice' }
const CLIENT_B = { sqid: 'sq-b', id: 102, display_name: 'Bob' }

async function setup({ online = true }: { online?: boolean } = {}) {
  vi.useFakeTimers()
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
  // Server-like defaults: creates/updates echo the request body back (the
  // real API snapshots what was sent), so engine snapshots match. Individual
  // tests override with mockRejectedValue(Once) or deferred promises.
  const echoMemo = ({ body }: { body: Record<string, any> }) => ({
    data: {
      id: 11,
      sqid: 'memo-sq',
      title: body.title,
      content: body.content,
      meeting_date: body.meeting_date ?? null,
      created_at: '2026-12-22T09:00:00Z',
      updated_at: '2026-12-22T09:00:00Z',
      case_notes: [],
    },
  })
  const echoNote = ({ body }: { body: Record<string, any> }) => ({
    data: {
      id: 21,
      sqid: 'note-sq',
      content: body.content,
      meeting_date: body.meeting_date ?? null,
      timestamp: '2026-12-22T09:00:00Z',
      last_updated_at: '2026-12-22T09:00:00Z',
      memo: body.memo_id != null
        ? { id: body.memo_id, sqid: 'memo-sq', title: 'Meeting write-up' }
        : null,
      client: CLIENT_A,
    },
  })
  api.createMemo.mockImplementation(echoMemo)
  api.updateMemo.mockImplementation(echoMemo)
  api.deleteMemo.mockResolvedValue({ data: null })
  api.getMemo.mockResolvedValue(memoResponse())
  api.createNote.mockImplementation(echoNote)
  api.updateNote.mockImplementation(echoNote)
  api.deleteNote.mockResolvedValue({ data: null })
  api.getNote.mockResolvedValue(noteResponse())

  const engine = useWriteUpEngine({
    projectId,
    pageGeneration,
    api: api as unknown as WriteUpApi,
    online: onlineRef,
  })
  return { engine, api, projectId, pageGeneration, online: onlineRef }
}

beforeEach(() => {
  ep.confirm.mockResolvedValue(undefined)
})

afterEach(() => {
  vi.useRealTimers()
  vi.clearAllMocks()
})

describe('adopting server state', () => {
  it('adopts the newest memo and loads its linked notes as saved sections', async () => {
    const { engine, api } = await setup()
    api.getNote.mockResolvedValue(noteResponse({
      content: 'Server note',
      meeting_date: '2026-12-22',
      memo: { id: 11, sqid: 'memo-sq', title: 'Monthly meeting' },
    }))

    await engine.adoptServerState([
      memoResponse({ case_notes: [NOTE_REF] }).data as never,
    ])

    expect(engine.memo.serverSqid).toBe('memo-sq')
    expect(engine.memo.title).toBe('Monthly meeting')
    expect(engine.memo.content).toBe('Memo body')
    expect(engine.memoDirty.value).toBe(false)
    expect(engine.sections).toHaveLength(1)
    const s = engine.sections[0]
    expect(s.serverSqid).toBe('note-sq')
    expect(s.serverNumericId).toBe(21)
    expect(s.clientName).toBe('Alice')
    expect(s.clientNumericId).toBe(101)
    expect(s.content).toBe('Server note')
    expect(engine.noteDirty(s)).toBe(false)
    expect(engine.hasUnsavedWork()).toBe(false)
    expect(engine.memoStatus().text).toBe('Saved')
    // A fully adopted document must not trigger any saves.
    expect(api.createMemo).not.toHaveBeenCalled()
    expect(api.createNote).not.toHaveBeenCalled()
    expect(api.updateNote).not.toHaveBeenCalled()
  })

  it('starts a blank session when the project has no memos', async () => {
    const { engine } = await setup()
    await engine.adoptServerState([])
    expect(engine.memo.serverSqid).toBeNull()
    expect(engine.sections).toHaveLength(0)
    expect(engine.hasUnsavedWork()).toBe(false)
  })

  it('skips memo-linked notes without a client (not editable as sections)', async () => {
    const { engine, api } = await setup()
    api.getNote.mockResolvedValue(noteResponse({ client: null }))
    await engine.adoptServerState([memoResponse({ case_notes: [NOTE_REF] }).data as never])
    expect(engine.sections).toHaveLength(0)
  })

  it('propagates a failed linked-note fetch so the page can retry the load', async () => {
    const { engine, api } = await setup()
    api.getNote.mockRejectedValue(new Error('fetch failed'))
    await expect(
      engine.adoptServerState([memoResponse({ case_notes: [NOTE_REF] }).data as never]),
    ).rejects.toThrow('fetch failed')
  })
})

describe('the memo anchor', () => {
  it('creates the memo before its notes, and the notes carry the memo id', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, 'hello')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).toHaveBeenCalledTimes(1)
    expect(api.createMemo).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({
        title: `Meeting write-up — ${formatDate(engine.memo.meetingDate)}`,
        content: '',
      }),
    }))
    expect(api.createNote).toHaveBeenCalledTimes(1)
    expect(api.createNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ client_id: 101, memo_id: 11, content: 'hello' }),
    }))
    // The anchor lands before anything hangs off it.
    expect(api.createMemo.mock.invocationCallOrder[0])
      .toBeLessThan(api.createNote.mock.invocationCallOrder[0])
  })

  it('a body-only memo POSTs with the fallback title (never lost for lack of a title)', async () => {
    const { engine, api } = await setup()
    engine.onMemoContentEdit('body typed without a title')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({
        title: `Meeting write-up — ${formatDate(engine.memo.meetingDate)}`,
      }),
    }))
  })

  it('uses the user\'s title when given, and PATCHes when it changes', async () => {
    const { engine, api } = await setup()
    engine.onMemoTitleEdit('Monthly meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ title: 'Monthly meeting' }),
    }))

    engine.onMemoTitleEdit('Renamed meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createMemo).toHaveBeenCalledTimes(1) // no second create
    expect(api.updateMemo).toHaveBeenCalledWith(expect.objectContaining({
      path: { memo_id: 'memo-sq' },
      body: expect.objectContaining({ title: 'Renamed meeting' }),
    }))
  })

  it('never creates records for whitespace-only input', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, '   ')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).not.toHaveBeenCalled()
    expect(api.createNote).not.toHaveBeenCalled()
    expect(engine.noteDirty(s)).toBe(false)
  })
})

describe('records persist (clearing never deletes)', () => {
  it('creates a note once, then PATCHes further edits', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, 'hello')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createNote).toHaveBeenCalledTimes(1)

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

describe('the meeting date', () => {
  it('is carried by the memo and every section PATCH; changing it re-syncs saved records', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    engine.onNoteEdit(s, 'Note text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(s.serverSqid).toBe('note-sq')
    api.updateNote.mockClear()
    api.updateMemo.mockClear()

    engine.memo.meetingDate = '2027-01-15'
    engine.onMeetingDateChange()
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.updateMemo).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ meeting_date: '2027-01-15' }),
    }))
    expect(api.updateNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ meeting_date: '2027-01-15' }),
    }))
    expect(engine.hasUnsavedWork()).toBe(false)
  })
})

describe('createFailed lifecycle (uncertain creates never auto-retry)', () => {
  it('excludes a failed memo create from every automatic flush until the user acts', async () => {
    const { engine, api } = await setup()
    api.createMemo.mockRejectedValueOnce(new Error('offline'))

    engine.onMemoContentEdit('body')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createMemo).toHaveBeenCalledTimes(1)
    expect(engine.memo.status).toBe('error')
    expect(engine.memo.createFailed).toBe(true)
    expect(engine.memo.error).toBe('offline')

    // Debounce ticks: not re-attempted.
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS * 10)
    expect(api.createMemo).toHaveBeenCalledTimes(1)

    // Pagehide / route-leave flush: not re-attempted.
    engine.flushInFlight({ keepalive: true })
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createMemo).toHaveBeenCalledTimes(1)

    // Typing more is explicit user action: autosave resumes.
    engine.onMemoContentEdit('body and more')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(api.createMemo).toHaveBeenCalledTimes(2)
    expect(engine.memo.status).toBe('idle')
  })

  it('excludes a failed note create from every automatic flush; other sections still save', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    api.createNote.mockRejectedValueOnce(new Error('offline'))

    engine.onNoteEdit(s, 'text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(api.createNote).toHaveBeenCalledTimes(1)
    expect(s.status).toBe('error')
    expect(s.createFailed).toBe(true)

    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS * 10)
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
  })

  it('links sections that were created before the memo existed once the memo lands', async () => {
    const { engine, api } = await setup()
    api.createMemo.mockRejectedValueOnce(new Error('offline'))
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]

    engine.onNoteEdit(s, 'text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    // The anchor failed, but the note was still saved — unlinked.
    expect(engine.memo.createFailed).toBe(true)
    expect(s.serverSqid).toBe('note-sq')
    expect(api.createNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ memo_id: null }),
    }))

    // Retry the anchor: the section PATCHes to join the meeting.
    api.updateNote.mockClear()
    engine.retryMemo()
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(engine.memo.serverSqid).toBe('memo-sq')
    expect(api.updateNote).toHaveBeenCalledWith(expect.objectContaining({
      body: expect.objectContaining({ memo_id: 11 }),
    }))
    expect(engine.hasUnsavedWork()).toBe(false)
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

describe('leave guards', () => {
  it('reports nothing unsaved after a clean adopt, and names parts while dirty', async () => {
    const { engine } = await setup()
    await engine.adoptServerState([memoResponse().data as never])

    expect(engine.hasUnsavedWork()).toBe(false)
    expect(engine.unsavedWorkParts()).toEqual([])

    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    engine.onNoteEdit(s, 'new text')
    expect(engine.hasUnsavedWork()).toBe(true)
    expect(engine.unsavedWorkParts()).toEqual(['1 case note'])

    engine.onMemoContentEdit('memo edit')
    expect(engine.unsavedWorkParts()).toEqual(['the project memo', '1 case note'])

    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(engine.hasUnsavedWork()).toBe(false)
    expect(engine.unsavedWorkParts()).toEqual([])
  })

  it('counts a failed create and an offline section as unsaved', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    const s = engine.sections[0]
    api.createNote.mockRejectedValueOnce(new Error('offline'))
    engine.onNoteEdit(s, 'text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    expect(engine.hasUnsavedWork()).toBe(true)
    expect(engine.unsavedWorkParts()).toEqual(['1 case note'])
  })

  it('an empty, never-saved section is not unsaved work (nothing to lose)', async () => {
    const { engine } = await setup()
    engine.addSection(CLIENT_A)
    expect(engine.hasUnsavedWork()).toBe(false)
    expect(engine.unsavedWorkParts()).toEqual([])
  })

  it('offers New meeting only when everything is saved, then resets to a fresh session', async () => {
    const { engine } = await setup()
    engine.addSection(CLIENT_A)
    engine.onMemoTitleEdit('Monthly meeting')
    expect(engine.canStartNewMeeting.value).toBe(false)

    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(engine.canStartNewMeeting.value).toBe(true)

    engine.addSection(CLIENT_B)
    engine.onNoteEdit(engine.sections[1], 'Bob text')
    expect(engine.canStartNewMeeting.value).toBe(false)

    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    expect(engine.canStartNewMeeting.value).toBe(true)

    engine.startNewMeeting()
    expect(engine.memo.title).toBe('')
    expect(engine.memo.content).toBe('')
    expect(engine.memo.serverSqid).toBeNull()
    expect(engine.memo.snapshot).toBeNull()
    expect(engine.sections).toHaveLength(0)
    expect(engine.memoDirty.value).toBe(false)
    // The previous records stay on the server: nothing was deleted.
    expect(ep.confirm).not.toHaveBeenCalled()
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

    expect(s.snapshot?.content).toBe('Note text') // old snapshot kept
  })
})

describe('deletion', () => {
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

  it('deleting the memo resets to a fresh session and keeps the note records', async () => {
    const { engine, api } = await setup()
    engine.addSection(CLIENT_A)
    engine.onMemoTitleEdit('Monthly meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS) // memo + note created
    api.deleteNote.mockClear()

    await engine.deleteMemo()

    expect(ep.confirm).toHaveBeenCalled()
    expect(api.deleteMemo).toHaveBeenCalledWith(expect.objectContaining({
      path: { memo_id: 'memo-sq' },
    }))
    // The linked notes survive on the server (SET_NULL) — never deleted here.
    expect(api.deleteNote).not.toHaveBeenCalled()
    expect(engine.memo.serverSqid).toBeNull()
    expect(engine.memo.title).toBe('')
    expect(engine.sections).toHaveLength(0)
    expect(engine.hasUnsavedWork()).toBe(false)
  })
})

describe('report download gating', () => {
  function stubLocationAssign() {
    const assign = vi.fn()
    vi.stubGlobal('location', { assign })
    return assign
  }

  it('flushes queued saves, then downloads without a warning when everything is saved', async () => {
    const { engine } = await setup()
    const assign = stubLocationAssign()

    engine.onMemoTitleEdit('Monthly meeting')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)
    engine.addSection(CLIENT_A)
    engine.onNoteEdit(engine.sections[0], 'Note text')
    await vi.advanceTimersByTimeAsync(AUTO_SAVE_MS)

    await engine.downloadReport()

    expect(ep.confirm).not.toHaveBeenCalled()
    expect(assign).toHaveBeenCalledWith('/api/memos/memo-sq/export/')
  })

  it('warns before downloading while a section is unsaved, and can be cancelled', async () => {
    const { engine, api } = await setup()
    const assign = stubLocationAssign()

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
