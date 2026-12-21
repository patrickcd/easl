<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { renderMarkdown } from '~/lib/markdown'

/**
 * Click-to-edit markdown note field (issue #59): rendered markdown in
 * display state, raw markdown in a textarea in edit state — replacing the
 * per-client Edit/Preview tabs. Typography (font size, line height,
 * padding) is aligned between the two states to minimise layout shift on
 * click, and edits auto-commit on blur.
 */

const props = defineProps<{
  modelValue: string
  /** Accessible name for the textarea (matches the row's margin header). */
  label: string
  placeholder?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [content: string]
  'editStart': []
  'editEnd': []
}>()

const editing = ref(false)
const draft = ref('')
const input = ref<{ textarea?: HTMLTextAreaElement }>()

const rendered = computed(() => renderMarkdown(props.modelValue))

/** Swap the rendered note for a raw textarea and focus it. */
async function beginEdit(): Promise<void> {
  if (editing.value)
    return
  draft.value = props.modelValue
  editing.value = true
  emit('editStart')
  await nextTick()
  // Focus without scrolling: pill clicks drive their own smooth
  // scrollIntoView, which an instant focus jump would cancel.
  input.value?.textarea?.focus({ preventScroll: true })
}

/** Blur commit: publish the draft and return to rendered markdown. */
function commit(): void {
  if (!editing.value)
    return
  editing.value = false
  emit('update:modelValue', draft.value.trim() ? draft.value : '')
  emit('editEnd')
}

defineExpose({ beginEdit })
</script>

<template>
  <div>
    <!-- Display state: a subtle warm hover tint signals editability
         without visible form borders. -->
    <div
      v-if="!editing"
      class="cursor-text rounded px-[11px] py-[5px] text-sm leading-normal hover:bg-[var(--ep-color-warning-light-9)]"
      tabindex="0"
      @click="beginEdit()"
      @keydown.enter.prevent="beginEdit()"
    >
      <!-- Content is sanitized markdown (see lib/markdown.ts). -->
      <!-- eslint-disable vue/no-v-html -->
      <div v-if="modelValue" v-html="rendered" />
      <!-- eslint-enable vue/no-v-html -->
      <el-text v-else size="small" type="info" class="italic">
        {{ placeholder ?? 'Click to add note…' }}
      </el-text>
    </div>

    <!-- Edit state: same font size, line height and padding as the display
         state; pale warm background matches the app's note styling. -->
    <template v-else>
      <el-input
        ref="input"
        v-model="draft"
        type="textarea"
        :autosize="{ minRows: 2, maxRows: 30 }"
        :aria-label="label"
        style="--ep-input-bg-color: var(--ep-color-warning-light-9)"
        @blur="commit()"
      />
      <el-text size="small" type="info">
        Supports **bold**, - lists, ### headings
      </el-text>
    </template>
  </div>
</template>
