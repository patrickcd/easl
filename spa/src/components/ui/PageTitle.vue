<script setup lang="ts">
defineProps({
  title: {
    type: String,
    required: true,
  },
  icon: {
    type: String,
    default: '',
  },
})
</script>

<template>
  <div class="page-title">
    <h3 class="title-with-icon">
      <AppIcon v-if="icon" :name="icon" class="title-icon" />
      {{ title }}
    </h3>
  </div>
</template>

<style scoped>
.page-title {
  margin-bottom: 20px;
}

.title-with-icon {
  display: flex;
  align-items: center;
  gap: 8px;
}

.title-icon {
  flex-shrink: 0;
}
</style>
