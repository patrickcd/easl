<script setup lang="ts">
// Shared header row for the write-up page's document sections (issue #78
// clean-up): the Project Memo panel and each per-client CaseNote card render
// the same row — title, autosave status tag, optional Retry and Delete — so
// it lives here instead of being duplicated per section.
//
// The "draft restored" alert is deliberately NOT part of this component: in
// the memo panel it belongs directly under the header, but in the CaseNote
// card it must sit in the card body, below the header slot.
interface SectionStatus {
  show: boolean
  tag: 'success' | 'warning' | 'info' | 'danger'
  text: string
}

defineProps<{
  title: string
  status: SectionStatus
  /** Show Retry (the section's last save attempt failed). */
  showRetry?: boolean
}>()

const emit = defineEmits<{ retry: [], delete: [] }>()
</script>

<template>
  <div class="flex items-center justify-between gap-2">
    <span class="font-semibold">{{ title }}</span>
    <span class="flex items-center gap-2">
      <el-tag v-if="status.show" :type="status.tag" size="small" effect="plain">
        {{ status.text }}
      </el-tag>
      <!-- Section-specific actions (the memo's "New write-up"). -->
      <slot />
      <el-button v-if="showRetry" size="small" type="danger" plain @click="emit('retry')">
        Retry
      </el-button>
      <el-button size="small" type="danger" text @click="emit('delete')">
        Delete
      </el-button>
    </span>
  </div>
</template>
