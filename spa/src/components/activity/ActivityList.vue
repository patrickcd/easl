<script setup lang="ts">
import type { ActivityOut } from '~/client'
import { activityDetailUrl, clientUrl, formatActivityTimestamp } from '~/lib/activity'

defineProps<{
  activities: ActivityOut[]
  loading?: boolean
  error?: string
  /** Show the search-toggle button in the card header (Django: `toggle_search`). */
  toggleSearch?: boolean
}>()

const emit = defineEmits<{ toggleSearch: [] }>()
</script>

<template>
  <el-card class="activity-card" shadow="never">
    <div class="flex items-center justify-between gap-2">
      <h2 class="m-0 text-xl font-semibold">
        Recent Activity
      </h2>
      <el-button
        v-if="toggleSearch"
        circle
        aria-label="Search and filter activity"
        title="Search and filter activity"
        @click="emit('toggleSearch')"
      >
        <AppIcon name="Search" />
      </el-button>
    </div>

    <el-skeleton v-if="loading" class="mt-4" :rows="5" animated />

    <el-alert
      v-else-if="error"
      class="mt-4"
      type="error"
      :title="error"
      :closable="false"
    />

    <el-empty v-else-if="activities.length === 0" description="No recent activity." />

    <ul v-else class="activity-list mt-1">
      <li v-for="activity in activities" :key="`${activity.type}-${activity.sqid}`" class="activity-item">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <a :href="activityDetailUrl(activity)" class="summary">
              <el-tag :type="activity.type === 'task' ? 'success' : 'primary'" size="small" class="type-tag">
                {{ activity.type === 'task' ? 'TASK' : 'NOTE' }}
              </el-tag>
              <strong>{{ activity.summary }}</strong>
            </a>
            <div class="related">
              <template v-if="activity.related_items && activity.related_items.length > 0">
                <a
                  v-for="item in activity.related_items"
                  :key="item.sqid"
                  :href="clientUrl(item.sqid)"
                  class="client-badge"
                >{{ item.display_name }}</a>
              </template>
              <span v-else class="no-clients">No clients</span>
            </div>
          </div>
          <div class="meta shrink-0 text-right text-sm leading-5">
            <div v-if="activity.actor" class="font-semibold">
              {{ activity.actor }}
            </div>
            <div>{{ formatActivityTimestamp(activity.timestamp) }}</div>
          </div>
        </div>
      </li>
    </ul>
  </el-card>
</template>

<style scoped>
.activity-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

/* Striped rows, themed for light/dark via Element Plus CSS variables. */
.activity-item {
  padding: 0.6rem 0.5rem;
}

.activity-item:nth-child(even) {
  background: var(--ep-fill-color-lighter);
}

.summary {
  color: inherit;
  text-decoration: none;
}

.summary:hover strong {
  text-decoration: underline;
}

.type-tag {
  margin-right: 0.5rem;
}

.related {
  margin-top: 0.3rem;
}

.client-badge {
  display: inline-block;
  padding: 1px 10px;
  margin: 2px 6px 2px 0;
  border-radius: 4px;
  background: var(--ep-fill-color);
  font-size: 0.85em;
  color: inherit;
  text-decoration: none;
}

.client-badge:hover {
  background: var(--ep-fill-color-dark);
}

.no-clients {
  color: var(--ep-text-color-secondary);
  font-size: 0.85em;
}

.meta {
  color: var(--ep-text-color-secondary);
}
</style>
