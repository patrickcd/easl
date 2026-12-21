<script setup lang="ts">
import type { ComponentPublicInstance } from 'vue'
import type { ClientEntry } from '~/composables/useSessionNotes'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { easlwebApiTasksListTasks } from '~/client'
import ClientPicker from '~/components/clients/ClientPicker.vue'
import EditableNoteField from '~/components/notes/EditableNoteField.vue'
import { useDetail } from '~/composables/useDetail'
import { useSessionNotes } from '~/composables/useSessionNotes'
import { formatDateTime, NOTE_CATEGORIES, projectUrl, taskTypeLabel } from '~/lib/activity'

/**
 * Client-focussed session note editor (issue #59): a high-density,
 * single-column editable structured document. The session header (meta row
 * + client pill scroll nav) sticks to the top of the viewport while the
 * global navigation scrolls away naturally; each client is a compact
 * margin-header row with click-to-edit markdown.
 */

const route = useRoute('/notes/ref/[sqid]/edit')
const router = useRouter()
const noteSqid = route.params.sqid

const {
  loading,
  error,
  sessionMeta,
  generalContent,
  clientEntries,
  hasUnsavedChanges,
  saveStatus,
  saveError,
  save,
  applyClientNames,
  setClients,
} = useSessionNotes(noteSqid)

// Linked task options for the Details popover: the user's own recent tasks.
const { data: myTasks, loading: tasksLoading } = useDetail(async () =>
  (await easlwebApiTasksListTasks<true>({ query: { mine: true, limit: 20 } })).data,
)

// --- Client pills & scroll nav -------------------------------------------

/** Which note is being edited (client id) — dark pill highlight. */
const activeId = ref<number | null>(null)

const clientIds = computed({
  get: () => clientEntries.value.map(entry => entry.clientId),
  set: ids => setClients(ids),
})

const initialClients = computed(() =>
  clientEntries.value.map(entry => ({ id: entry.clientId, display_name: entry.label })),
)

function onClientsNamed(clients: Array<{ id: number, display_name: string }>) {
  applyClientNames(Object.fromEntries(clients.map(client => [client.id, client.display_name])))
}

// Programmatic handles for each client row's editable field, so a pill
// click can scroll to the row and immediately enter edit mode.
type EditableNoteFieldInstance = ComponentPublicInstance & { beginEdit: () => Promise<void> }
const noteFields = new Map<number, EditableNoteFieldInstance>()

function setFieldRef(clientId: number) {
  return (el: Element | ComponentPublicInstance | null): void => {
    if (el && '$el' in el)
      noteFields.set(clientId, el as EditableNoteFieldInstance)
    else
      noteFields.delete(clientId)
  }
}

function focusEntry(entry: ClientEntry): void {
  activeId.value = entry.clientId
  document.getElementById(`client-${entry.clientId}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  void noteFields.get(entry.clientId)?.beginEdit()
}

function onEditEnd(): void {
  activeId.value = null
  void save()
}

// --- Sticky header measurement -------------------------------------------
// Rows carry a scroll-margin-top so a jumped-to row is never obscured by
// the sticky session header, whatever height it currently wraps to.

const headerEl = ref<HTMLElement>()
const headerHeight = ref(0)
let headerObserver: ResizeObserver | undefined

onMounted(() => {
  headerObserver = new ResizeObserver(() => {
    headerHeight.value = headerEl.value?.offsetHeight ?? 0
  })
  if (headerEl.value)
    headerObserver.observe(headerEl.value)
})

onBeforeUnmount(() => headerObserver?.disconnect())

const exportUrl = computed(() => `/api/case-notes/${noteSqid}/export/`)

// --- Saving on exit --------------------------------------------------------

onBeforeRouteLeave(async () => await save())

function onBeforeUnload(event: BeforeUnloadEvent) {
  if (hasUnsavedChanges.value) {
    void save(true)
    event.preventDefault()
    event.returnValue = ''
  }
}

onMounted(() => window.addEventListener('beforeunload', onBeforeUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', onBeforeUnload))

// Keep the client picker's label source of truth in sync with loaded
// clients even if the picker's own `named` event has not fired yet.
watch(initialClients, (clients) => {
  applyClientNames(Object.fromEntries(clients.map(client => [client.id, client.display_name])))
})
</script>

<template>
  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="8" animated />

  <div v-else>
    <!-- Sticky session header: meta row + client pill scroll nav. The
         global navigation above scrolls out of view naturally. -->
    <div
      ref="headerEl"
      class="sticky top-0 z-10 border-b border-[var(--ep-border-color-light)] bg-[var(--ep-bg-color)] px-2 pb-2 pt-3 -mx-2 md:px-4 md:-mx-4"
    >
      <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <el-button
          link
          size="small"
          aria-label="Back to note"
          title="Back to note"
          @click="router.push(`/notes/ref/${noteSqid}`)"
        >
          <AppIcon name="ArrowLeft" />
        </el-button>

        <RouterLink
          v-if="sessionMeta.projectId != null"
          :to="projectUrl(sessionMeta.projectId)"
          class="text-base font-semibold"
        >
          {{ sessionMeta.projectName }}
        </RouterLink>
        <span v-else class="text-base font-semibold">Session note</span>

        <el-text size="small" type="info">
          {{ formatDateTime(sessionMeta.timestamp) }}
        </el-text>

        <el-text v-if="saveStatus === 'saving'" size="small" type="info">
          Saving…
        </el-text>
        <el-text v-else-if="saveStatus === 'error'" size="small" type="danger">
          Save failed: {{ saveError }}
        </el-text>
        <el-text v-else-if="hasUnsavedChanges" size="small" type="info">
          Unsaved changes…
        </el-text>
        <el-text v-else size="small" type="info">
          All changes saved
        </el-text>

        <div class="flex-grow" />

        <!-- Formatting help lives here once, not per client. -->
        <el-popover placement="bottom-end" width="360" trigger="click">
          <template #reference>
            <el-button link size="small" aria-label="Formatting tips" title="Formatting tips">
              <AppIcon name="QuestionFilled" />
            </el-button>
          </template>
          <p class="m-0">
            <strong>Writing tips</strong>
          </p>
          <p class="m-0">
            Notes support some simple formatting. Type:
          </p>
          <ul class="mb-1 mt-1 pl-4">
            <li><code># My heading</code> — a large heading</li>
            <li><code>## My section</code> — a smaller heading</li>
            <li><code>**important**</code> — <strong>important</strong></li>
            <li><code>*noted*</code> — <em>noted</em></li>
            <li><code>- point one</code> — bullet lists</li>
            <li><code>1. first</code> — numbered lists</li>
          </ul>
          <el-text size="small" type="info">
            Leave a blank line between paragraphs. Anything else is kept as
            plain text in the Word export.
          </el-text>
        </el-popover>

        <el-popover placement="bottom-end" width="360" trigger="click">
          <template #reference>
            <el-button link size="small">
              <AppIcon name="User" class="mr-1" />
              Clients ({{ clientEntries.length }})
            </el-button>
          </template>
          <ClientPicker
            v-model="clientIds"
            :initial-clients="initialClients"
            @named="onClientsNamed"
          />
        </el-popover>

        <el-popover placement="bottom-end" width="320" trigger="click">
          <template #reference>
            <el-button link size="small">
              Details
            </el-button>
          </template>
          <el-form label-position="top" size="small" @submit.prevent>
            <el-form-item label="Category">
              <el-select v-model="sessionMeta.category" class="w-full">
                <el-option
                  v-for="category in NOTE_CATEGORIES"
                  :key="category.value"
                  :label="category.label"
                  :value="category.value"
                />
              </el-select>
            </el-form-item>
            <el-form-item label="Linked Task">
              <el-select
                v-model="sessionMeta.taskRecordId"
                placeholder="No linked task"
                clearable
                filterable
                :loading="tasksLoading"
                class="w-full"
              >
                <el-option
                  v-for="task in myTasks ?? []"
                  :key="task.id"
                  :label="`${taskTypeLabel(task.task_type)} — ${formatDateTime(task.date)}`"
                  :value="task.id"
                />
              </el-select>
            </el-form-item>
          </el-form>
        </el-popover>
      </div>

      <!-- Client scroll nav: notes written (green) vs untouched (grey),
           active client highlighted dark. -->
      <div class="mt-2 flex flex-wrap gap-1">
        <el-tag
          v-for="entry in clientEntries"
          :key="entry.clientId"
          size="small"
          class="cursor-pointer"
          :type="entry.content.trim() ? 'success' : 'info'"
          :effect="entry.clientId === activeId ? 'dark' : 'plain'"
          @click="focusEntry(entry)"
        >
          {{ entry.label }}
        </el-tag>
        <el-text v-if="!clientEntries.length" size="small" type="info">
          No clients linked yet — use “Clients” above.
        </el-text>
      </div>
    </div>

    <!-- Editable document column, constrained to a comfortable width
         inside the existing page shell. -->
    <div class="mx-auto max-w-3xl">
      <!-- General Session Notes: meeting-wide context; the legacy shared
           blob hydrates here until per-client notes exist. -->
      <section class="flex items-baseline gap-4 border-b border-[var(--ep-border-color-lighter)] py-2">
        <div class="w-36 shrink-0 text-right">
          <el-text size="small" type="info" class="font-semibold uppercase">
            General Notes
          </el-text>
        </div>
        <div class="min-w-0 flex-1">
          <EditableNoteField
            v-model="generalContent"
            label="General session notes"
            placeholder="Click to add session-wide notes…"
            @edit-start="activeId = null"
            @edit-end="onEditEnd"
          />
        </div>
      </section>

      <!-- One margin-header row per client in the session. -->
      <section
        v-for="entry in clientEntries"
        :id="`client-${entry.clientId}`"
        :key="entry.clientId"
        :style="{ scrollMarginTop: `${headerHeight + 12}px` }"
        class="flex items-baseline gap-4 border-b border-[var(--ep-border-color-lighter)] py-2"
      >
        <div class="w-36 shrink-0 text-right text-sm font-semibold leading-snug">
          <span>{{ entry.label }}</span>
          <!-- Per-client Word reports arrive with the ClientNote[] API;
               the existing session export stands in for now. -->
          <a
            :href="exportUrl"
            class="ml-1 inline-block align-middle opacity-40 hover:opacity-100"
            :aria-label="`Download Word report for ${entry.label}`"
            title="Download Word report"
          >
            <AppIcon name="Download" :size="13" />
          </a>
          <div v-if="!entry.content.trim()">
            <el-text size="small" type="info">
              no notes yet
            </el-text>
          </div>
        </div>

        <div class="min-w-0 flex-1">
          <EditableNoteField
            :ref="setFieldRef(entry.clientId)"
            :model-value="entry.content"
            :label="entry.label"
            @update:model-value="entry.content = $event"
            @edit-start="activeId = entry.clientId"
            @edit-end="onEditEnd"
          />
        </div>
      </section>
    </div>
  </div>
</template>
