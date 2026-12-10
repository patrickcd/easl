<script setup lang="ts">
import { appOutdated } from '~/version'

function reload() {
  window.location.reload()
}

function dismiss() {
  appOutdated.value = false
}
</script>

<template>
  <el-alert
    v-if="appOutdated"
    class="update-banner"
    type="warning"
    :closable="false"
    show-icon
  >
    <template #title>
      A new version of the portal is available — reload to get the latest
      features and fixes.
    </template>
    <el-button size="small" type="warning" @click="reload">
      Reload now
    </el-button>
    <el-button size="small" text @click="dismiss">
      Dismiss
    </el-button>
  </el-alert>
</template>

<style scoped>
.update-banner {
  max-width: 60rem;
  width: calc(100% - 2rem);
  margin: 0 auto;
}
</style>
