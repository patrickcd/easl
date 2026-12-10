<script setup lang="ts">
import type { CaseNoteHistoryEntry } from '~/client'
import { useWindowSize } from '@vueuse/core'
import { computed, ref, watch } from 'vue'
import { easlwebApiNotesNoteHistory } from '~/client'
import { formatDateTime } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'

const props = defineProps<{ noteSqid: string }>()
const visible = defineModel<boolean>({ required: true })

// Full-height sheet on phones, comfortable side panel on larger screens.
const { width } = useWindowSize()
const size = computed(() => (width.value < 768 ? '100%' : '560px'))

const entries = ref<CaseNoteHistoryEntry[]>([])
const loading = ref(false)
const error = ref('')

// Refresh on every open so the list reflects edits made since it was
// last looked at.
watch(visible, async (open) => {
  if (!open)
    return
  loading.value = true
  error.value = ''
  try {
    const result = await easlwebApiNotesNoteHistory<true>({
      path: { note_id: props.noteSqid },
    })
    entries.value = result.data
  }
  catch (err) {
    error.value = extractErrorMessage(err)
  }
  finally {
    loading.value = false
  }
})

function actorName(entry: CaseNoteHistoryEntry): string {
  return entry.actor?.full_name ?? 'Unknown'
}

// Field diffs can hold a whole note's worth of text; keep entries scannable
// (the full text is on the note itself).
const MAX_CHANGE_LENGTH = 140
function shorten(value: string): string {
  return value.length > MAX_CHANGE_LENGTH
    ? `${value.slice(0, MAX_CHANGE_LENGTH)}…`
    : value
}
</script>

<template>
  <el-drawer v-model="visible" title="Change History" :size="size">
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <el-skeleton v-else-if="loading" :rows="5" animated />
    <el-empty v-else-if="!entries.length" description="No changes recorded" />
    <el-timeline v-else>
      <el-timeline-item
        v-for="entry in entries"
        :key="entry.id"
        :timestamp="formatDateTime(entry.timestamp)"
        :type="entry.action === 'deleted' ? 'danger' : undefined"
      >
        <p>
          <strong>{{ actorName(entry) }}</strong>
          {{ entry.action }} the note
        </p>
        <ul v-if="entry.changes?.length">
          <li v-for="(change, index) in entry.changes" :key="index">
            <strong>{{ change.field }}:</strong>
            <template v-if="change.old">
              <del>{{ shorten(change.old) }}</del>
              →
            </template>
            {{ change.new ? shorten(change.new) : '(empty)' }}
          </li>
        </ul>
        <el-text v-if="entry.remote_addr" size="small" type="info">
          IP {{ entry.remote_addr }}
        </el-text>
      </el-timeline-item>
    </el-timeline>
  </el-drawer>
</template>
