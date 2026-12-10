<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed } from 'vue'
import { formatNumber } from '~/lib/format'
import { useDashboardStore } from '~/stores/dashboard'

const store = useDashboardStore()
const { kpis } = storeToRefs(store)

const cards = computed(() => [
  {
    label: 'Total sessions delivered',
    value: kpis.value ? formatNumber(kpis.value.total_sessions_delivered, 2) : '—',
  },
  {
    label: 'Target sessions to date',
    value: kpis.value ? formatNumber(kpis.value.target_sessions_to_date) : '—',
  },
  {
    label: 'Target per quarter',
    value: kpis.value ? formatNumber(kpis.value.target_per_quarter, 2) : '—',
  },
  {
    label: 'Total contracts',
    value: kpis.value ? String(kpis.value.total_contracts) : '—',
  },
  {
    label: 'Total projects',
    value: kpis.value ? String(kpis.value.total_projects) : '—',
  },
])
</script>

<template>
  <div class="grid grid-cols-2 gap-4 lg:grid-cols-5 sm:grid-cols-3">
    <el-card v-for="card in cards" :key="card.label" shadow="never">
      <div class="text-center">
        <div class="text-xs text-[color:var(--ep-text-color-secondary)]">
          {{ card.label }}
        </div>
        <div class="mt-1 text-2xl font-bold">
          {{ card.value }}
        </div>
      </div>
    </el-card>
  </div>
</template>
