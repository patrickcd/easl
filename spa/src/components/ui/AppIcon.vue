<script setup lang="ts">
import type { Component } from 'vue'
import { computed } from 'vue'
import { resolveIcon } from '~/lib/iconUtils'

interface Props {
  name: string | Component
  size?: number | string
  class?: string
}

const props = defineProps<Props>()

const iconComponent = computed(() => {
  if (typeof props.name === 'string') {
    return resolveIcon(props.name)
  }
  return props.name as Component
})
</script>

<template>
  <el-icon :size="size" :class="props.class">
    <component :is="iconComponent" v-if="iconComponent" />
  </el-icon>
</template>
