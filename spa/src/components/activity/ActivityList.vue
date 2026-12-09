<script setup lang="ts">
import type { ActivityOut } from '~/client'
import { activityDetailUrl, activitySummary, activityTypeTag, clientUrl, formatActivityTimestamp } from '~/lib/activity'

defineProps<{
  activities: ActivityOut[]
  loading?: boolean
  error?: string
  /** Show the search-toggle button in the card header (Django: `toggle_search`). */
  toggleSearch?: boolean
  /** Sqid of the client whose page the feed is shown on; that client is rendered as
   *  plain text in the Clients column rather than a link back to the current page. */
  currentClientSqid?: string
}>()

const emit = defineEmits<{ toggleSearch: [] }>()
</script>

<template>
  <el-card shadow="never">
    <template #header>
      <div class="flex items-center justify-between">
        <el-text tag="strong">
          Recent Activity
        </el-text>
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
    </template>

    <el-alert v-if="error" type="error" :title="error" :closable="false" />

    <el-skeleton v-else-if="loading" :rows="5" animated />

    <el-table v-else :data="activities" stripe empty-text="No recent activity.">
      <el-table-column label="Activity" min-width="220">
        <template #default="{ row }">
          <RouterLink :to="activityDetailUrl(row as ActivityOut)" class="mr-2 align-middle">
            <el-tag :type="activityTypeTag(row.type).type" size="default" effect="dark">
              <span class="inline-flex items-center gap-1">
                <AppIcon :name="activityTypeTag(row.type).icon" />
                {{ activityTypeTag(row.type).label }}
              </span>
            </el-tag>
          </RouterLink>
          <RouterLink :to="activityDetailUrl(row as ActivityOut)">
            <strong>{{ activitySummary(row as ActivityOut) }}</strong>
          </RouterLink>
        </template>
      </el-table-column>
      <el-table-column label="Clients" min-width="180">
        <template #default="{ row }">
          <template v-if="row.related_items && row.related_items.length > 0">
            <el-tag
              v-for="item in row.related_items"
              :key="item.sqid"
              size="small"
              type="info"
              class="mx-1"
            >
              <RouterLink v-if="item.sqid !== currentClientSqid" :to="clientUrl(item.sqid)">
                {{ item.display_name }}
              </RouterLink>
              <template v-else>
                {{ item.display_name }}
              </template>
            </el-tag>
          </template>
          <span v-else>No clients</span>
        </template>
      </el-table-column>
      <el-table-column label="When" width="190" align="right">
        <template #default="{ row }">
          <div>{{ row.actor }}</div>
          <div>{{ formatActivityTimestamp(row.timestamp) }}</div>
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>
