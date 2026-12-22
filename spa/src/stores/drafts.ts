import { defineStore } from 'pinia'
import { reactive, ref, watch } from 'vue'
import { useUserStore } from '~/stores/user'

/**
 * Local-first draft persistence (issue #68).
 *
 * One store owns all `localStorage`-backed drafts for note/memo editing
 * surfaces. Keys are namespaced by surface so multiple pages can share the
 * store without colliding, e.g.:
 *
 *   writeup:memo:{project id}          — the Write Up page's memo section
 *   writeup:note:{project id}:{client sqid} — one client section
 *   note:edit:{note sqid}              — the note edit page (issue #75)
 *   note:new                           — the new-note header form (issue #75)
 *
 * Entries are schema-versioned: an entry written by another version of the
 * shape is discarded rather than half-interpreted. Drafts are small markdown
 * strings, so synchronous string storage is fine at this scale (a year of
 * write-ups would not approach the ~5 MB quota).
 *
 * Accepted degradations (see issue #68): localStorage is per-browser-profile,
 * so drafts do not follow staff across machines, and a cold start with no
 * connection cannot reach the SPA at all.
 */

const STORAGE_PREFIX = 'easl-draft'
const SCHEMA_VERSION = 1

export interface DraftEntry<T = unknown> {
  /** Schema version of the entry shape. */
  v: number
  /** ISO timestamp of the last local write ("Draft restored from {time}"). */
  savedAt: string
  data: T
}

/**
 * Namespaced keys per surface. Projects have no sqid, so their numeric id
 * keys the namespace — it never leaves the browser.
 */
export const draftKeys = {
  writeupMemo: (projectId: number) => `writeup:memo:${projectId}`,
  writeupNote: (projectId: number, clientSqid: string) =>
    `writeup:note:${projectId}:${clientSqid}`,
  noteEdit: (noteSqid: string) => `note:edit:${noteSqid}`,
  noteNew: () => 'note:new',
}

/**
 * The #68 conflict policy's comparison: has the server record moved on since
 * the moment a draft started (its `baseUpdated` snapshot of the record's
 * last-updated timestamp)? A missing server timestamp counts as "never
 * updated" (not newer); a missing base means nothing anchors the draft to
 * the record's current state, so the server counts as newer.
 */
export function isServerNewer(serverUpdated: string | null, baseUpdated: string | null): boolean {
  if (serverUpdated === null)
    return false
  if (baseUpdated === null)
    return true
  return new Date(serverUpdated).getTime() > new Date(baseUpdated).getTime()
}

function fullKey(key: string): string {
  return `${STORAGE_PREFIX}:${key}`
}

/**
 * Records which account the drafts belong to — never a draft itself, so
 * readAll()'s prefix check skips it.
 */
const OWNER_KEY = `${STORAGE_PREFIX}-owner`

function storedOwner(): string | null {
  try {
    return localStorage.getItem(OWNER_KEY)
  }
  catch {
    return null
  }
}

function parseEntry(raw: string): DraftEntry | null {
  try {
    const entry = JSON.parse(raw) as DraftEntry
    if (entry && entry.v === SCHEMA_VERSION && typeof entry.savedAt === 'string')
      return entry
  }
  catch {
    // Corrupt or foreign entry — ignore it.
  }
  return null
}

function readAll(accessible: { value: boolean }): Record<string, DraftEntry> {
  const entries: Record<string, DraftEntry> = {}
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const storageKey = localStorage.key(i)
      if (!storageKey?.startsWith(`${STORAGE_PREFIX}:`))
        continue
      const entry = parseEntry(localStorage.getItem(storageKey) ?? '')
      if (entry)
        entries[storageKey.slice(STORAGE_PREFIX.length + 1)] = entry
    }
  }
  catch {
    // localStorage unavailable (e.g. blocked cookies) — run without drafts.
    accessible.value = false
  }
  return entries
}

export const useDraftsStore = defineStore('drafts', () => {
  // Reactive mirror of localStorage: same-tab writes go through write()/clear()
  // (reactivity for "unfinished write-up" hints), the `storage` event covers
  // other tabs.
  const storageAccessible = { value: true }
  const entries = reactive<Record<string, DraftEntry>>(readAll(storageAccessible))
  /**
   * False once a write is known to fail (quota, blocked storage): consumers
   * must not claim "saved on this device". The in-memory copy still covers
   * the current session.
   */
  const durable = ref(storageAccessible.value)
  /** True once the drafts have been bound to the signed-in account. Until
   * then every persisted entry may belong to a different user of this
   * browser, so reads and writes are gated off entirely. */
  const ownerReady = ref(false)

  // Drafts hold one account's unsent text, so they never cross accounts on a
  // shared browser: the first write stamps the owner, and a later sign-in as
  // a different user purges everything before it can be read.
  function bindOwner(username: string) {
    if (storedOwner() === username) {
      ownerReady.value = true
      return
    }
    try {
      localStorage.removeItem(OWNER_KEY)
    }
    catch {
      // Ignore — the purge below covers the in-memory mirror.
    }
    for (const key of Object.keys(entries)) {
      delete entries[key]
      try {
        localStorage.removeItem(fullKey(key))
      }
      catch {
        // Ignore — nothing depends on removal succeeding.
      }
    }
    try {
      localStorage.setItem(OWNER_KEY, username)
    }
    catch {
      // Storage is failing anyway; `durable` will surface it on the next write.
    }
    ownerReady.value = true
  }

  const userStore = useUserStore()
  watch(() => userStore.user?.username, (username) => {
    if (username)
      bindOwner(username)
  }, { immediate: true })

  window.addEventListener('storage', (event) => {
    if (!event.key?.startsWith(`${STORAGE_PREFIX}:`))
      return
    const key = event.key.slice(STORAGE_PREFIX.length + 1)
    if (event.newValue === null) {
      delete entries[key]
    }
    else {
      const entry = parseEntry(event.newValue)
      if (entry)
        entries[key] = entry
    }
  })

  /**
   * The draft for *key*, or null. Entries from another schema version read
   * as absent.
   */
  function read<T>(key: string): DraftEntry<T> | null {
    // Nothing reads until the account is bound: a persisted entry may belong
    // to a different user of this browser.
    if (!ownerReady.value)
      return null
    const entry = entries[key]
    return entry && entry.v === SCHEMA_VERSION ? (entry as DraftEntry<T>) : null
  }

  function write<T>(key: string, data: T): void {
    // No writes before the account is bound: they could mix a previous
    // user's stored drafts with the new user's text.
    if (!ownerReady.value)
      return
    const entry: DraftEntry<T> = {
      v: SCHEMA_VERSION,
      savedAt: new Date().toISOString(),
      data,
    }
    entries[key] = entry
    try {
      localStorage.setItem(fullKey(key), JSON.stringify(entry))
    }
    catch {
      // Quota or privacy mode: keep the in-memory draft for this session,
      // but tell consumers so they never claim device persistence.
      durable.value = false
    }
  }

  function clear(key: string): void {
    delete entries[key]
    try {
      localStorage.removeItem(fullKey(key))
    }
    catch {
      // Ignore — nothing depends on removal succeeding.
    }
  }

  /** Whether an unsaved draft exists for *key* (reactive). */
  function has(key: string): boolean {
    return read(key) !== null
  }

  /**
   * All draft keys belonging to one project's Write Up surface — powers the
   * "unfinished write-up" hint on the project detail page.
   */
  function writeUpKeys(projectId: number): string[] {
    // Empty until the account is bound (same rule as read()).
    if (!ownerReady.value)
      return []
    const notePrefix = `writeup:note:${projectId}:`
    return Object.keys(entries).filter(
      key => key === draftKeys.writeupMemo(projectId) || key.startsWith(notePrefix),
    )
  }

  return { read, write, clear, has, writeUpKeys, isDurable: durable }
})
