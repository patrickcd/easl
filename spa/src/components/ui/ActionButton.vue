<script setup lang="ts">
import { Delete, Plus, Right } from '@element-plus/icons-vue'
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Visual/action variant: `"add-new"` | `"edit"` | `"delete"` | `"link"` | `"warning"` */
    action?: 'add-new' | 'edit' | 'delete' | 'link' | 'warning'
  }>(),
  { action: 'edit' },
)

const buttonType = computed(() => {
  switch (props.action) {
    case 'add-new':
      return 'success'
    case 'edit':
      return 'primary'
    case 'delete':
      return 'danger'
    case 'warning':
      return 'warning'
    case 'link':
      return 'info'
    default:
      return 'primary'
  }
})
</script>

<template>
  <!-- add-new: circle success button with Plus icon -->
  <el-button
    v-if="action === 'add-new'"
    :type="buttonType"
    circle
    :icon="Plus"
    v-bind="$attrs"
  />

  <!-- delete: danger button with icon -->
  <el-button
    v-else-if="action === 'delete'"
    :type="buttonType"
    :icon="Delete"
    v-bind="$attrs"
  >
    <slot />
  </el-button>

  <!-- link: text-style button with arrow -->
  <el-button
    v-else-if="action === 'link'"
    :type="buttonType"
    text
    :icon="Right"
    v-bind="$attrs"
  >
    <slot />
  </el-button>

  <!-- edit (default): primary button, no icon -->
  <el-button
    v-else
    :type="buttonType"
    v-bind="$attrs"
  >
    <slot />
  </el-button>
</template>
