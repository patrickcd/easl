<template>
  <div class="filter-bar">
    <div
      v-for="filter in filterGroups"
      :key="filter.key"
      class="filter-group"
    >
      <label class="filter-label">{{ filter.label }}</label>
      <select
        :value="store.state[filter.key]"
        @change="onFilterChange(filter.key, ($event.target as HTMLSelectElement).value)"
        class="filter-select"
      >
        <option value="">All</option>
        <option
          v-for="opt in filter.options"
          :key="opt"
          :value="opt"
        >{{ opt }}</option>
      </select>
    </div>

    <button
      @click="clearFilters"
      class="clear-btn"
      title="Clear all filters"
    >
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M20 5H9l-7 7 7 7h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2z"/>
        <line x1="18" y1="9" x2="12" y2="15"/>
        <line x1="12" y1="9" x2="18" y2="15"/>
      </svg>
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useFiltersStore } from '../stores/filters';

const store = useFiltersStore();

const filterGroups = computed(() => [
  { key: 'year' as const, label: 'Year', options: ['2024', '2025', '2026'] },
  { key: 'quarter' as const, label: 'Quarter', options: ['Q1', 'Q2', 'Q3', 'Q4'] },
  { key: 'month' as const, label: 'Month', options: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'] },
  { key: 'contract' as const, label: 'Contract', options: store.contractOptions },
  { key: 'project' as const, label: 'Project', options: store.projectOptions },
  { key: 'borough' as const, label: 'Borough', options: store.boroughOptions },
  { key: 'clinician' as const, label: 'Clinician', options: store.clinicianOptions },
  { key: 'targets' as const, label: 'Targets', options: store.targetOptions },
]);

function onFilterChange(key: keyof typeof store.state, value: string) {
  if (value === '') {
    store.clearFilter(key);
  } else {
    store.setFilter(key, value);
  }
}

function clearFilters() {
  store.clearAll();
}
</script>

<style scoped>
.filter-bar {
  display: flex;
  align-items: flex-end;
  gap: 0.75rem;
  padding: 0.75rem 0;
  flex-wrap: wrap;
}

.filter-group {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  flex: 1 1 0;
  min-width: 120px;
}

.filter-label {
  font-size: 0.7rem;
  font-weight: 700;
  color: #555;
  letter-spacing: 0.03em;
}

.filter-select {
  padding: 0.4rem 0.5rem;
  border: 1px solid #d0d0d0;
  border-radius: 4px;
  font-size: 0.85rem;
  background: white;
  min-width: 100px;
}

.clear-btn {
  padding: 0.4rem;
  border: 1px solid #d0d0d0;
  border-radius: 4px;
  background: white;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #666;
  flex-shrink: 0;
}

.clear-btn:hover {
  background: #f0f4f8;
  color: #22A7F0;
}
</style>
