<template>
  <div class="kpi-row">
    <div class="kpi-card">
      <div class="kpi-title">Total Sessions Delivered</div>
      <div class="kpi-value">{{ kpi?.sessionsDelivered != null ? formatNumber(kpi.sessionsDelivered, 2) : formatNumber(totals.sessionsDelivered, 2) }}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">Target Sessions to date</div>
      <div class="kpi-value">{{ kpi?.targetSessions != null ? formatNumber(kpi.targetSessions, 0) : formatNumber(totals.targetToDate, 0) }}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">Target per Quarter</div>
      <div class="kpi-value">{{ kpi?.targetPerQuarter != null ? formatNumber(kpi.targetPerQuarter, 2) : formatNumber(totals.targetPerQtr, 2) }}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">Total Contracts</div>
      <div class="kpi-value">{{ kpi?.totalContracts != null ? kpi.totalContracts : totals.sessionsDelivered > 0 ? dataStore.contractTableData.filter(r => r.targetPerQtr !== null).length : 8 }}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">Total Projects</div>
      <div class="kpi-value">{{ kpi?.totalProjects != null ? kpi.totalProjects : 104 }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useDashboardDataStore } from '../stores/data';
import { useFiltersStore } from '../stores/filters';

const dataStore = useDashboardDataStore();
const filtersStore = useFiltersStore();
const totals = dataStore.totals;

const kpi = computed(() => filtersStore.kpiData);

function formatNumber(value: number | undefined | null, decimals: number): string {
  if (value === undefined || value === null) return '';
  return value.toLocaleString('en-GB', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}
</script>

<style scoped>
.kpi-row {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 1rem;
}

.kpi-card {
  border: 1px solid #81D4FA;
  border-radius: 6px;
  padding: 1.25rem 1rem;
  text-align: center;
  background: white;
}

.kpi-title {
  font-size: 0.75rem;
  font-weight: 700;
  color: #555;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  margin-bottom: 0.5rem;
}

.kpi-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: #1a1a1a;
}
</style>
