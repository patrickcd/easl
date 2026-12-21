import type { CaseNoteOut } from '~/client'
import { useDebounceFn } from '@vueuse/core'
import { computed, reactive, ref, watch } from 'vue'
import { easlwebApiNotesGetNote, easlwebApiNotesUpdateNote, easlwebApiNotesUpdateNoteContent } from '~/client'
import { extractErrorMessage } from '~/lib/api'

/**
 * Data adapter for the client-focussed session-note editor (issue #59).
 *
 * The backend is in flux: today a CaseNote is one shared `content` blob with
 * an m2m client list; the target model is a Session header with per-client
 * ClientNote children. This composable decouples the Update view from that
 * change by exposing the normalized shape the UI works with:
 *
 *   { sessionMeta, generalContent, clientEntries }
 *
 * Demo fallback (until per-client endpoints exist): clientEntries are
 * hydrated from the m2m client list, the legacy `content` blob maps into the
 * top "General Session Notes" block, and per-client entries are serialised
 * back into the blob as `### {client label}` sections when saving. When the
 * Session -> ClientNote[] API lands, only this adapter changes.
 */

/** One client's note within the session document. */
export interface ClientEntry {
  /** Numeric client id (never exposed in URLs; labels come from the API). */
  clientId: number
  /** Display label for the margin header and the pill scroll nav. */
  label: string
  content: string
  /** Per-client update times arrive with the ClientNote[] API. */
  updatedAt?: string
}

/** Session-level context shown in the sticky session header. */
export interface SessionMeta {
  projectId: number | null
  projectName: string
  /** Session date — the note's creation timestamp. */
  timestamp: string
  category: string
  taskRecordId: number | null
  authorName: string
}

const AUTO_SAVE_MS = 2000

/** Headings like `### Jane Roe (aka Tiny)` delimit per-client sections. */
function clientSectionHeading(line: string, lowered: Map<string, ClientEntry>): ClientEntry | undefined {
  const match = /^#{1,6}[ \t](.*)$/.exec(line)
  if (!match)
    return undefined
  return lowered.get(match[1].trim().toLowerCase())
}

function trimBlankEdges(text: string): string {
  return text.replace(/^\s+/, '').replace(/\s+$/, '')
}

/**
 * Split the legacy blob into the general block and per-client sections.
 * Sections whose heading matches a client label (case-insensitive, first
 * occurrence wins) hydrate that client's entry; everything else — including
 * headings that match no current client — stays in the general block.
 */
function parseBlob(content: string, entries: ClientEntry[]): string {
  // First wins so duplicate labels cannot steal an earlier section.
  const lowered = new Map<string, ClientEntry>()
  for (const entry of entries) {
    const key = entry.label.trim().toLowerCase()
    if (!lowered.has(key))
      lowered.set(key, entry)
  }

  const claimed = new Set<number>()
  const buckets = new Map<number, string[]>()
  const general: string[] = []
  let target: ClientEntry | null = null

  for (const line of content.split('\n')) {
    const heading = clientSectionHeading(line, lowered)
    if (heading && !claimed.has(heading.clientId)) {
      claimed.add(heading.clientId)
      target = heading
      buckets.set(heading.clientId, [])
      continue // the heading itself is the margin header, not content
    }
    if (target)
      buckets.get(target.clientId)!.push(line)
    else
      general.push(line)
  }

  for (const entry of entries)
    entry.content = trimBlankEdges((buckets.get(entry.clientId) ?? []).join('\n'))

  return trimBlankEdges(general.join('\n'))
}

/** The saved server state the editor compares against. */
interface SavedState {
  project_id: number | null
  task_record_id: number | null
  category: string
  content: string
  client_ids: number[]
}

export function useSessionNotes(noteSqid: string) {
  const loading = ref(false)
  const error = ref('')

  const sessionMeta = reactive<SessionMeta>({
    projectId: null,
    projectName: '',
    timestamp: '',
    category: '',
    taskRecordId: null,
    authorName: '',
  })
  const generalContent = ref('')
  const clientEntries = ref<ClientEntry[]>([])

  /** id -> display name; the authoritative source for entry labels. */
  const clientNames = ref<Record<number, string>>({})

  // --- Saving -------------------------------------------------------------

  /** Rebuild the legacy blob: general block, then one section per client. */
  function buildBlob(): string {
    const parts: string[] = []
    const general = generalContent.value.trim()
    if (general)
      parts.push(general)
    const seen = new Set<string>()
    for (const entry of clientEntries.value) {
      const key = entry.label.trim().toLowerCase()
      const content = entry.content.trim()
      // Duplicate labels cannot round-trip through headings — first wins.
      if (!content || seen.has(key))
        continue
      seen.add(key)
      parts.push(`### ${entry.label}\n\n${content}`)
    }
    return parts.join('\n\n')
  }

  function snapshot(): SavedState {
    return {
      project_id: sessionMeta.projectId,
      task_record_id: sessionMeta.taskRecordId,
      category: sessionMeta.category,
      content: buildBlob(),
      client_ids: clientEntries.value.map(entry => entry.clientId),
    }
  }

  const lastSaved = ref<SavedState | null>(null)
  const hydrated = ref(false)
  const saveStatus = ref<'' | 'saving' | 'saved' | 'error'>('')
  const saveError = ref('')

  function sameIds(a: number[], b: number[]): boolean {
    return a.length === b.length && b.every(id => a.includes(id))
  }

  function sameDetails(a: SavedState, b: SavedState): boolean {
    return a.project_id === b.project_id
      && a.task_record_id === b.task_record_id
      && a.category === b.category
      && sameIds(a.client_ids, b.client_ids)
  }

  const hasUnsavedChanges = computed(() => {
    const saved = lastSaved.value
    if (!saved)
      return false
    const current = snapshot()
    return current.content !== saved.content || !sameDetails(current, saved)
  })

  let saveInFlight: Promise<boolean> | null = null

  function persistChanges(keepalive = false): Promise<boolean> {
    if (saveInFlight)
      return saveInFlight
    saveInFlight = (async () => {
      while (hasUnsavedChanges.value && lastSaved.value) {
        const current = snapshot()
        saveStatus.value = 'saving'
        saveError.value = ''
        try {
          if (sameDetails(current, lastSaved.value)) {
            await easlwebApiNotesUpdateNoteContent<true>({
              path: { note_id: noteSqid },
              body: { content: current.content },
              keepalive,
              throwOnError: true,
            })
          }
          else {
            await easlwebApiNotesUpdateNote<true>({
              path: { note_id: noteSqid },
              body: current,
              keepalive,
              throwOnError: true,
            })
          }
          lastSaved.value = current
          saveStatus.value = 'saved'
        }
        catch (err) {
          saveStatus.value = 'error'
          saveError.value = extractErrorMessage(err)
          return false
        }
      }
      return true
    })().finally(() => {
      saveInFlight = null
    })
    return saveInFlight
  }

  const scheduleSave = useDebounceFn(persistChanges, AUTO_SAVE_MS)

  watch([generalContent, clientEntries, () => sessionMeta.category, () => sessionMeta.taskRecordId], () => {
    if (hydrated.value && hasUnsavedChanges.value)
      scheduleSave()
  }, { deep: true })

  // --- Loading ------------------------------------------------------------

  function hydrateFromNote(note: CaseNoteOut): void {
    sessionMeta.projectId = note.project?.id ?? null
    sessionMeta.projectName = note.project?.name ?? ''
    sessionMeta.timestamp = note.timestamp
    sessionMeta.category = note.category
    sessionMeta.taskRecordId = note.task_record?.id ?? null
    sessionMeta.authorName = note.author.full_name

    const names: Record<number, string> = {}
    const entries: ClientEntry[] = (note.clients ?? []).map((client) => {
      names[client.id] = client.display_name
      return { clientId: client.id, label: client.display_name, content: '' }
    })
    clientNames.value = names

    generalContent.value = parseBlob(note.content, entries)
    clientEntries.value = entries
  }

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      const { data: note } = await easlwebApiNotesGetNote<true>({
        path: { note_id: noteSqid },
      })
      hydrateFromNote(note)
      lastSaved.value = snapshot()
      hydrated.value = true
    }
    catch (err) {
      error.value = extractErrorMessage(err)
    }
    finally {
      loading.value = false
    }
  }

  // --- Client list edits ----------------------------------------------------

  /**
   * Merge resolved display names (from ClientPicker's `named` event) into
   * the label source of truth and refresh existing entry labels.
   */
  function applyClientNames(names: Record<number, string>): void {
    for (const [id, name] of Object.entries(names))
      clientNames.value[Number(id)] = name
    for (const entry of clientEntries.value) {
      const name = clientNames.value[entry.clientId]
      if (name)
        entry.label = name
    }
  }

  /**
   * Replace the linked client list. Removing a client must not lose their
   * words: any note they had is folded back into the general block (the
   * legacy blob has nowhere else to keep it).
   */
  function setClients(ids: number[]): void {
    const existing = new Map(clientEntries.value.map(entry => [entry.clientId, entry]))
    clientEntries.value = ids.map((id) => {
      return existing.get(id) ?? {
        clientId: id,
        label: clientNames.value[id] ?? `Client #${id}`,
        content: '',
      }
    })
    for (const entry of existing.values()) {
      if (ids.includes(entry.clientId) || !entry.content.trim())
        continue
      const folded = `**${entry.label}**\n\n${entry.content.trim()}`
      generalContent.value = generalContent.value.trim()
        ? `${generalContent.value.trim()}\n\n${folded}`
        : folded
    }
  }

  void load()

  return {
    loading,
    error,
    sessionMeta,
    generalContent,
    clientEntries,
    hasUnsavedChanges,
    saveStatus,
    saveError,
    /** Flush pending changes immediately (blur commit, route leave). */
    save: persistChanges,
    applyClientNames,
    setClients,
  }
}
