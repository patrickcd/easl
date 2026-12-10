<script setup lang="ts">
import type { TargetProgressRow } from '~/client'
import { ref, watch } from 'vue'
import {
  easlwebApiContractsContractTargetProgress,
  easlwebApiProjectsProjectTargetProgress,
} from '~/client'
import { formatDate, projectUrl } from '~/lib/activity'
import { extractErrorMessage } from '~/lib/api'

const props = withDefaults(
  defineProps<{
    /** Exactly one of these identifies the scope. */
    contractId?: number
    projectId?: number
    /** Show the period pickers (hidden when the parent owns the period). */
    pickers?: boolean
  }>(),
  { pickers: true },
)

// The period is parent-controlled when bound (contract page reuses its
// report form's dates — one set of pickers per page); otherwise the card
// owns it (project page), defaulting to the last 2 full months plus the
// current month to date — the same window the report form defaults to.
function isoDate(d: Date): string {
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${mm}-${dd}`
}
const periodStart = defineModel<string>('periodStart')
const periodEnd = defineModel<string>('periodEnd')
// Note: defineModel defaults can't be used here (their options are hoisted
// out of setup(), so they may not reference local helpers) — initialise
// unbound (project page) models imperatively instead.
const now = new Date()
periodStart.value ??= isoDate(new Date(now.getFullYear(), now.getMonth() - 2, 1))
periodEnd.value ??= isoDate(now)

const rows = ref<TargetProgressRow[]>([])
const loading = ref(false)
const error = ref('')
// Stale-response guard: only the latest request may write state.
let seq = 0

async function fetchProgress() {
  if (props.contractId === undefined && props.projectId === undefined)
    return
  if (!periodStart.value || !periodEnd.value)
    return
  const current = ++seq
  loading.value = true
  error.value = ''
  try {
    const result = props.contractId !== undefined
      ? await easlwebApiContractsContractTargetProgress<true>({
          path: { contract_id: props.contractId },
          query: {
            period_start: periodStart.value,
            period_end: periodEnd.value,
          },
        })
      : await easlwebApiProjectsProjectTargetProgress<true>({
          path: { project_id: props.projectId! },
          query: {
            period_start: periodStart.value,
            period_end: periodEnd.value,
          },
        })
    if (current !== seq)
      return
    rows.value = result.data.rows ?? []
  }
  catch (err) {
    if (current !== seq)
      return
    error.value = extractErrorMessage(err)
  }
  finally {
    if (current === seq)
      loading.value = false
  }
}

// Re-fetch on scope or period change; the pages derive the ids from the
// route params, so this also covers navigating between entities, where
// vue-router reuses the component instance.
watch(
  () => [props.contractId, props.projectId, periodStart.value, periodEnd.value],
  () => void fetchProgress(),
  { immediate: true },
)

function progressStatus(pct: number): 'success' | 'warning' | undefined {
  if (pct >= 100)
    return 'success'
  if (pct < 50)
    return 'warning'
  return undefined
}
</script>

<template>
  <el-card shadow="never" header="Target Progress">
    <el-form v-if="pickers" :inline="true" @submit.prevent>
      <el-form-item label="From:" class="mb-0">
        <el-date-picker
          v-model="periodStart"
          type="date"
          value-format="YYYY-MM-DD"
          placeholder="Period start"
        />
      </el-form-item>
      <el-form-item label="To:" class="mb-0">
        <el-date-picker
          v-model="periodEnd"
          type="date"
          value-format="YYYY-MM-DD"
          placeholder="Period end"
        />
      </el-form-item>
    </el-form>

    <el-alert type="info" :closable="false" show-icon class="mb-4">
      <template #title>
        How Target Progress is calculated
      </template>
      <div>
        The From and To dates define an inclusive reporting period.
        <strong>Target (period)</strong> is the original target value prorated
        for the dates in the target window that overlap From–To, using both
        the start and end dates. <strong>Delivered</strong> is the number of
        Task Records dated within From–To for the project (each Task Record
        counts once; session counts are not used). Progress is
        Delivered ÷ Target (period) × 100. Only targets whose own start and
        end dates overlap From–To are shown.
      </div>
    </el-alert>

    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <el-skeleton v-else-if="loading" :rows="4" animated />

    <el-table v-else :data="rows" empty-text="No targets overlap this period.">
      <el-table-column label="Project" min-width="170">
        <template #default="{ row }">
          <RouterLink :to="projectUrl(row.project_id)">
            {{ row.project_name }}
          </RouterLink>
        </template>
      </el-table-column>
      <el-table-column label="Target" min-width="170">
        <template #default="{ row }">
          <div>{{ row.target_name }}</div>
          <!-- Raw window, so the prorated "Target (period)" figure is
               traceable to the underlying Target record. -->
          <el-text size="small" type="info">
            {{ formatDate(row.start_date) }} – {{ formatDate(row.end_date) }}
          </el-text>
        </template>
      </el-table-column>
      <el-table-column label="Target (period)" width="120" align="right">
        <template #default="{ row }">
          {{ row.target_value }}
        </template>
      </el-table-column>
      <el-table-column label="Delivered" width="90" align="right">
        <template #default="{ row }">
          {{ row.delivered }}
        </template>
      </el-table-column>
      <el-table-column label="Progress" min-width="160">
        <template #default="{ row }">
          <el-progress
            v-if="row.pct !== null"
            :percentage="Math.min(row.pct, 100)"
            :status="progressStatus(row.pct)"
            :format="() => `${row.pct}%`"
          />
          <el-text v-else type="info">
            No target value
          </el-text>
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>
