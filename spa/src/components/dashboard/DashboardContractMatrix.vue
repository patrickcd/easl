<script setup lang="ts">
import type { ContractMatrixProjectRow, ContractMatrixRow } from '~/client'
import { computed } from 'vue'
import { formatNumber } from '~/lib/format'
import { useDashboardStore } from '~/stores/dashboard'

const store = useDashboardStore()

const totals = computed(() => {
  const sum = (pick: (row: ContractMatrixRow) => number) =>
    store.matrix.reduce((acc, row) => acc + pick(row), 0)
  return {
    targetPerQuarter: sum(row => row.target_per_quarter),
    targetToDate: sum(row => row.target_to_date),
    sessionsDelivered: sum(row => row.sessions_delivered),
  }
})

/** Summary footer: totals across all visible contract rows. */
function summary() {
  return [
    'Total',
    '',
    formatNumber(totals.value.targetPerQuarter, 2),
    formatNumber(totals.value.targetToDate, 2),
    formatNumber(totals.value.sessionsDelivered, 2),
  ]
}
</script>

<template>
  <el-card shadow="never" class="w-full">
    <template #header>
      <span class="text-sm font-bold">Contracts matrix</span>
    </template>
    <el-table
      :data="store.matrix"
      show-summary
      :summary-method="summary"
      empty-text="No sessions recorded for the selected period"
    >
      <el-table-column type="expand">
        <template #default="{ row }">
          <el-table :data="(row as ContractMatrixRow).projects" size="small">
            <el-table-column prop="name" label="Project" min-width="160" />
            <el-table-column label="Target per quarter" align="right">
              <template #default="{ row: p }">
                {{ formatNumber((p as ContractMatrixProjectRow).target_per_quarter, 2) }}
              </template>
            </el-table-column>
            <el-table-column label="Target to date" align="right">
              <template #default="{ row: p }">
                {{ formatNumber((p as ContractMatrixProjectRow).target_to_date, 2) }}
              </template>
            </el-table-column>
            <el-table-column label="Sessions delivered" align="right">
              <template #default="{ row: p }">
                {{ formatNumber((p as ContractMatrixProjectRow).sessions_delivered, 2) }}
              </template>
            </el-table-column>
          </el-table>
        </template>
      </el-table-column>
      <el-table-column prop="contract_name" label="Contract" min-width="180" />
      <el-table-column label="Target per quarter" align="right" width="150">
        <template #default="{ row }">
          {{ formatNumber((row as ContractMatrixRow).target_per_quarter, 2) }}
        </template>
      </el-table-column>
      <el-table-column label="Target to date" align="right" width="140">
        <template #default="{ row }">
          {{ formatNumber((row as ContractMatrixRow).target_to_date, 2) }}
        </template>
      </el-table-column>
      <el-table-column label="Sessions delivered" align="right" width="150">
        <template #default="{ row }">
          {{ formatNumber((row as ContractMatrixRow).sessions_delivered, 2) }}
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>
