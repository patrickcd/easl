<script setup lang="ts">
// Minimal WYSIWYG rich text editor for note content (issue #64).
//
// The component's contract is a plain markdown string via v-model: the
// backend keeps storing markdown in CaseNote.content, and both consumers
// of that field (marked + DOMPurify in the spa, cmarkgfm in the Word
// export) parse CommonMark — which is what tiptap-markdown emits. Staff
// never see or type markdown syntax; the toolbar offers exactly the
// constructs the Word export understands (headings, bold, italic,
// lists, links).
import type { Editor } from '@tiptap/core'
import type { MarkdownStorage } from 'tiptap-markdown'
import Link from '@tiptap/extension-link'
import Placeholder from '@tiptap/extension-placeholder'
import StarterKit from '@tiptap/starter-kit'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import { Markdown } from 'tiptap-markdown'
import { computed, reactive, ref, watch } from 'vue'
import AppIcon from '~/components/ui/AppIcon.vue'

interface Props {
  modelValue: string
  placeholder?: string
  /** Focus at the end of the content on mount (e.g. a freshly created note). */
  autofocus?: boolean
}

const props = defineProps<Props>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

function getMarkdown(ed: Editor): string {
  return (ed.storage as { markdown?: MarkdownStorage }).markdown?.getMarkdown() ?? ''
}

// Whether the editor body currently has focus (issue #78): drives toolbar
// visibility so unfocused text boxes stay clean.
const editorFocused = ref(false)

// Last markdown string emitted via update:modelValue. The parent's autosave
// loop echoes it straight back as the modelValue prop; tracking it lets the
// watch below skip that echo without re-serializing the whole document on
// every keystroke.
let lastEmitted = props.modelValue

const editor = useEditor({
  content: props.modelValue,
  autofocus: props.autofocus ? 'end' : false,
  extensions: [
    StarterKit.configure({
      heading: { levels: [1, 2, 3] },
    }),
    Link.configure({
      openOnClick: false,
      autolink: true,
      linkOnPaste: true,
      defaultProtocol: 'https',
    }),
    Placeholder.configure({ placeholder: props.placeholder ?? '' }),
    Markdown.configure({
      // Raw HTML in the source is never interpreted — content stays in the
      // markdown subset shared by the spa renderer and the Word export.
      html: false,
      linkify: true,
      transformPastedText: true,
    }),
  ],
  onUpdate: ({ editor: ed }) => {
    const markdown = getMarkdown(ed)
    lastEmitted = markdown
    emit('update:modelValue', markdown)
  },
  onSelectionUpdate: refreshToolbar,
  onTransaction: refreshToolbar,
  onFocus: () => {
    editorFocused.value = true
  },
  onBlur: () => {
    editorFocused.value = false
  },
})

// ---- v-model: sync inbound value into the editor -------------------------
// The parent echoes back what this component emitted (autosave loop): values
// matching lastEmitted are that echo and need no work at all. Remaining
// external changes still go through the inequality check, so applying them
// never resets the cursor needlessly.
watch(() => props.modelValue, (value) => {
  const ed = editor.value
  if (!ed)
    return
  if (value === lastEmitted)
    return
  if (value !== getMarkdown(ed))
    ed.commands.setContent(value, false)
})

// ---- toolbar state -------------------------------------------------------
const tb = reactive({
  bold: false,
  italic: false,
  h1: false,
  h2: false,
  h3: false,
  bulletList: false,
  orderedList: false,
  link: false,
  canUndo: false,
  canRedo: false,
})

function refreshToolbar() {
  const ed = editor.value
  if (!ed)
    return
  tb.bold = ed.isActive('bold')
  tb.italic = ed.isActive('italic')
  tb.h1 = ed.isActive('heading', { level: 1 })
  tb.h2 = ed.isActive('heading', { level: 2 })
  tb.h3 = ed.isActive('heading', { level: 3 })
  tb.bulletList = ed.isActive('bulletList')
  tb.orderedList = ed.isActive('orderedList')
  tb.link = ed.isActive('link')
  tb.canUndo = ed.can().undo()
  tb.canRedo = ed.can().redo()
}

function run(fn: (ed: Editor) => void) {
  if (editor.value)
    fn(editor.value)
}

// The seven toggle tools, data-driven so the repeated button attribute
// pattern lives once in the template (issue #78 clean-up) — and so every
// toggle gets aria-pressed for screen readers. The link button (popover
// anchor) and undo/redo (disabled state) don't fit the toggle shape and
// stay hand-written below.
interface ToolDef {
  key: 'bold' | 'italic' | 'h1' | 'h2' | 'h3' | 'bulletList' | 'orderedList'
  label: string
  text: string
  /** Class for styled text glyphs ('B', 'I'); omit for plain text. */
  textClass?: string
  command: (ed: Editor) => void
}

const tools: ToolDef[] = [
  {
    key: 'bold',
    label: 'Bold',
    text: 'B',
    textClass: 'rte-bold',
    command: ed => ed.chain().focus().toggleBold().run(),
  },
  {
    key: 'italic',
    label: 'Italic',
    text: 'I',
    textClass: 'rte-italic',
    command: ed => ed.chain().focus().toggleItalic().run(),
  },
  {
    key: 'h1',
    label: 'Heading 1',
    text: 'H1',
    command: ed => ed.chain().focus().toggleHeading({ level: 1 }).run(),
  },
  {
    key: 'h2',
    label: 'Heading 2',
    text: 'H2',
    command: ed => ed.chain().focus().toggleHeading({ level: 2 }).run(),
  },
  {
    key: 'h3',
    label: 'Heading 3',
    text: 'H3',
    command: ed => ed.chain().focus().toggleHeading({ level: 3 }).run(),
  },
  {
    key: 'bulletList',
    label: 'Bulleted list',
    text: '• List',
    command: ed => ed.chain().focus().toggleBulletList().run(),
  },
  {
    key: 'orderedList',
    label: 'Numbered list',
    text: '1. List',
    command: ed => ed.chain().focus().toggleOrderedList().run(),
  },
]

// ---- link popover --------------------------------------------------------
// linkVisible keeps the toolbar up while the popover is open: focus then sits
// in the (teleported) popover input, not the editor.
const linkVisible = ref(false)
const linkUrl = ref('')

const showToolbar = computed(() => editorFocused.value || linkVisible.value)

function onLinkPopoverShow() {
  linkVisible.value = true
  linkUrl.value = (editor.value?.getAttributes('link').href as string | undefined) ?? ''
}

function applyLink() {
  const url = linkUrl.value.trim()
  run((ed) => {
    const chain = ed.chain().focus().extendMarkRange('link')
    if (url)
      chain.setLink({ href: url }).run()
    else
      chain.unsetLink().run()
  })
  linkVisible.value = false
}

function removeLink() {
  run(ed => ed.chain().focus().extendMarkRange('link').unsetLink().run())
  linkVisible.value = false
}
</script>

<template>
  <div class="rte">
    <!-- mousedown.prevent (bubbles from every button) keeps focus in the
         editor: without it the blur would hide the toolbar mid-click. -->
    <div v-if="editor" v-show="showToolbar" class="rte-toolbar" @mousedown.prevent>
      <button
        v-for="tool in tools"
        :key="tool.key"
        type="button"
        class="rte-btn"
        :class="{ 'is-active': tb[tool.key] }"
        :aria-pressed="tb[tool.key]"
        :title="tool.label"
        :aria-label="tool.label"
        @click="run(tool.command)"
      >
        <span v-if="tool.textClass" :class="tool.textClass">{{ tool.text }}</span>
        <template v-else>
          {{ tool.text }}
        </template>
      </button>
      <el-popover :width="300" trigger="click" @show="onLinkPopoverShow" @hide="linkVisible = false">
        <template #reference>
          <button type="button" class="rte-btn" :class="{ 'is-active': tb.link }" title="Link" aria-label="Link">
            <AppIcon name="Link" />
          </button>
        </template>
        <el-input
          v-model="linkUrl"
          size="small"
          placeholder="https://…"
          aria-label="Link URL"
          @keyup.enter="applyLink"
        />
        <div class="rte-link-actions">
          <el-button size="small" @click="removeLink">
            Remove
          </el-button>
          <el-button size="small" type="primary" @click="applyLink">
            Apply
          </el-button>
        </div>
      </el-popover>
      <span class="rte-spring" />
      <button type="button" class="rte-btn" :disabled="!tb.canUndo" title="Undo" aria-label="Undo" @click="run(ed => ed.chain().focus().undo().run())">
        <AppIcon name="RefreshLeft" />
      </button>
      <button type="button" class="rte-btn" :disabled="!tb.canRedo" title="Redo" aria-label="Redo" @click="run(ed => ed.chain().focus().redo().run())">
        <AppIcon name="RefreshRight" />
      </button>
    </div>
    <EditorContent :editor="editor" class="rte-body" />
  </div>
</template>

<!-- Exception to the "Element Plus styling only" convention: a ProseMirror
     contenteditable renders its own document nodes (h1/h2/p/ul/ol), which
     cannot be reached with component props or inline styles. Kept to the
     minimum needed for the editor internals. -->
<style scoped>
.rte {
  width: 100%;
  border: 1px solid var(--ep-border-color);
  border-radius: var(--ep-border-radius-base);
  background: var(--ep-input-bg-color, var(--ep-fill-color-blank));
}

.rte-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px;
  padding: 4px 6px;
  border-bottom: 1px solid var(--ep-border-color);
}

.rte-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 30px;
  height: 28px;
  padding: 0 8px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--ep-text-color-regular);
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
}

.rte-btn:hover {
  background: var(--ep-fill-color);
  color: var(--ep-text-color-primary);
}

.rte-btn.is-active {
  background: var(--ep-color-primary-light-9);
  color: var(--ep-color-primary);
}

.rte-btn:disabled {
  opacity: 0.35;
  cursor: default;
  background: transparent;
}

.rte-bold {
  font-weight: 700;
}

.rte-italic {
  font-family: Georgia, 'Times New Roman', serif;
  font-style: italic;
}

.rte-spring {
  flex: 1;
}

.rte-link-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}

.rte-body :deep(.ProseMirror) {
  outline: none;
  min-height: 12rem;
  padding: 8px 16px 16px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}

/* Placeholder (from @tiptap/extension-placeholder) */
.rte-body :deep(.ProseMirror p.is-editor-empty:first-child)::before {
  content: attr(data-placeholder);
  float: left;
  height: 0;
  color: var(--ep-text-color-placeholder);
  pointer-events: none;
}
</style>
