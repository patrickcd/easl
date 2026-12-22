import type { UserOut } from '~/client'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { draftKeys, isServerNewer, useDraftsStore } from './drafts'
import { useUserStore } from './user'

const PREFIX = 'easl-draft:'
const OWNER_KEY = 'easl-draft-owner'

function rawEntry(data: unknown, savedAt = '2026-12-22T10:00:00.000Z'): string {
  return JSON.stringify({ v: 1, savedAt, data })
}

/**
 * Bind the drafts store to a signed-in account (the store watches the user
 * store, so the assignment needs a tick to reach bindOwner).
 */
async function bindAs(username: string): Promise<void> {
  const userStore = useUserStore()
  userStore.user = { username } as UserOut
  await nextTick()
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
})

describe('drafts store: persistence basics', () => {
  it('round-trips a write through read()', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    drafts.write('writeup:memo:1', { title: 'Meeting' })

    const entry = drafts.read<{ title: string }>('writeup:memo:1')
    expect(entry).not.toBeNull()
    expect(entry?.data).toEqual({ title: 'Meeting' })
    expect(entry?.savedAt).toBeTruthy()
    expect(Number.isNaN(Date.parse(entry!.savedAt))).toBe(false)
    expect(drafts.has('writeup:memo:1')).toBe(true)
  })

  it('survives a fresh store (simulated reload) for the same account', async () => {
    await bindAs('amy')
    useDraftsStore().write('writeup:memo:1', { title: 'Meeting' })

    // New pinia = fresh store instance, like a page reload.
    setActivePinia(createPinia())
    await bindAs('amy')
    const drafts = useDraftsStore()
    expect(drafts.read<{ title: string }>('writeup:memo:1')?.data).toEqual({ title: 'Meeting' })
  })

  it('clear() removes the entry from memory and storage', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    drafts.write('writeup:memo:1', { title: 'Meeting' })
    drafts.clear('writeup:memo:1')

    expect(drafts.read('writeup:memo:1')).toBeNull()
    expect(localStorage.getItem(`${PREFIX}writeup:memo:1`)).toBeNull()
  })
})

describe('drafts store: schema versioning', () => {
  it('discards entries written by another schema version', async () => {
    localStorage.setItem(`${PREFIX}writeup:memo:1`, JSON.stringify({ v: 99, savedAt: 'x', data: {} }))
    localStorage.setItem(`${PREFIX}writeup:memo:2`, '{not json')
    await bindAs('amy')
    const drafts = useDraftsStore()

    expect(drafts.read('writeup:memo:1')).toBeNull()
    expect(drafts.read('writeup:memo:2')).toBeNull()
    expect(drafts.has('writeup:memo:1')).toBe(false)
  })

  it('ignores non-draft localStorage keys entirely', async () => {
    localStorage.setItem('unrelated', rawEntry({ x: 1 }))
    await bindAs('amy')
    const drafts = useDraftsStore()

    expect(drafts.read('unrelated')).toBeNull()
    // And the foreign key never enters the draft namespace.
    expect(drafts.writeUpKeys(1)).toEqual([])
  })
})

describe('drafts store: owner binding', () => {
  it('gates reads and writes off entirely until the account is bound', async () => {
    const drafts = useDraftsStore()
    // A draft left behind by a previous user of this browser must be invisible.
    localStorage.setItem(`${PREFIX}writeup:memo:1`, rawEntry({ title: 'stale' }))

    expect(drafts.read('writeup:memo:1')).toBeNull()
    expect(drafts.has('writeup:memo:1')).toBe(false)
    expect(drafts.writeUpKeys(1)).toEqual([])

    drafts.write('writeup:memo:2', { title: 'new' })
    expect(localStorage.getItem(`${PREFIX}writeup:memo:2`)).toBeNull()
  })

  it('purges all drafts when a different account signs in', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    drafts.write('writeup:memo:1', { title: 'amy text' })
    expect(drafts.read('writeup:memo:1')).not.toBeNull()

    await bindAs('bob')

    expect(drafts.read('writeup:memo:1')).toBeNull()
    expect(localStorage.getItem(`${PREFIX}writeup:memo:1`)).toBeNull()
    expect(localStorage.getItem(OWNER_KEY)).toBe('bob')
  })

  it('re-binding the same account keeps the drafts', async () => {
    await bindAs('amy')
    useDraftsStore().write('writeup:memo:1', { title: 'amy text' })

    // Watcher re-fires with the same username (e.g. a refetch) — no purge.
    await bindAs('amy')
    expect(useDraftsStore().read('writeup:memo:1')).not.toBeNull()
  })
})

describe('drafts store: durability', () => {
  it('flags isDurable false when a write hits a quota/storage failure, but keeps the session copy', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    expect(drafts.isDurable).toBe(true)

    vi.spyOn(localStorage, 'setItem').mockImplementation(() => {
      throw new DOMException('QuotaExceededError')
    })
    drafts.write('writeup:memo:1', { title: 'Meeting' })

    expect(drafts.isDurable).toBe(false)
    // The in-memory mirror still covers the current session.
    expect(drafts.read<{ title: string }>('writeup:memo:1')?.data).toEqual({ title: 'Meeting' })
  })
})

describe('drafts store: cross-tab sync', () => {
  it('picks up writes made by another tab via the storage event', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()

    window.dispatchEvent(new StorageEvent('storage', {
      key: `${PREFIX}writeup:memo:1`,
      newValue: rawEntry({ title: 'from another tab' }),
    }))

    expect(drafts.read<{ title: string }>('writeup:memo:1')?.data).toEqual({ title: 'from another tab' })
  })

  it('drops entries another tab cleared', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    drafts.write('writeup:memo:1', { title: 'mine' })

    window.dispatchEvent(new StorageEvent('storage', {
      key: `${PREFIX}writeup:memo:1`,
      newValue: null,
    }))

    expect(drafts.read('writeup:memo:1')).toBeNull()
  })

  it('ignores storage events for keys outside the draft namespace', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()

    window.dispatchEvent(new StorageEvent('storage', {
      key: `${OWNER_KEY}`,
      newValue: 'bob',
    }))

    expect(drafts.read('easl-draft-owner')).toBeNull()
    expect(drafts.writeUpKeys(1)).toEqual([])
  })
})

describe('drafts store: writeUpKeys scoping', () => {
  it('returns only the keys belonging to one project', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    drafts.write(draftKeys.writeupMemo(1), { title: 'p1 memo' })
    drafts.write(draftKeys.writeupNote(1, 'sq-a'), { content: 'p1 note' })
    drafts.write(draftKeys.writeupNote(2, 'sq-b'), { content: 'p2 note' })
    drafts.write('note:edit:sq-c', { content: 'other surface' })

    const keys = drafts.writeUpKeys(1)
    expect(keys).toHaveLength(2)
    expect(keys).toContain(draftKeys.writeupMemo(1))
    expect(keys).toContain(draftKeys.writeupNote(1, 'sq-a'))
  })
})

describe('drafts store: note surface keys (issue #75)', () => {
  it('namespaces note edit drafts per note sqid, the new-note form globally', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    drafts.write(draftKeys.noteEdit('sq-1'), { content: 'being edited' })
    drafts.write(draftKeys.noteEdit('sq-2'), { content: 'another note' })
    drafts.write(draftKeys.noteNew(), { projectId: 1 })

    expect(drafts.has(draftKeys.noteEdit('sq-1'))).toBe(true)
    expect(drafts.has(draftKeys.noteEdit('sq-2'))).toBe(true)
    expect(drafts.has(draftKeys.noteNew())).toBe(true)
    expect(drafts.read<{ content: string }>(draftKeys.noteEdit('sq-1'))?.data).toEqual({ content: 'being edited' })
  })

  it('keeps note surface keys out of the write-up key set', async () => {
    await bindAs('amy')
    const drafts = useDraftsStore()
    drafts.write(draftKeys.noteEdit('sq-1'), { content: 'x' })
    drafts.write(draftKeys.noteNew(), { projectId: 1 })
    drafts.write(draftKeys.writeupMemo(3), { title: 'w' })

    expect(drafts.writeUpKeys(3)).toEqual([draftKeys.writeupMemo(3)])
  })
})

describe('isServerNewer (#68 conflict policy)', () => {
  it('is false when the server record was never updated', () => {
    expect(isServerNewer(null, '2026-01-01T00:00:00Z')).toBe(false)
  })

  it('is true when the draft has no base timestamp to anchor to', () => {
    expect(isServerNewer('2026-01-01T00:00:00Z', null)).toBe(true)
  })

  it('compares strictly: an unchanged record does not discard the draft', () => {
    expect(isServerNewer('2026-01-02T10:00:00Z', '2026-01-02T10:00:00Z')).toBe(false)
    expect(isServerNewer('2026-01-02T10:00:01Z', '2026-01-02T10:00:00Z')).toBe(true)
    expect(isServerNewer('2026-01-02T09:59:59Z', '2026-01-02T10:00:00Z')).toBe(false)
  })
})
