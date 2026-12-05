<template>
  <BaseChart
    :key="dataStore.dataVersion"
    title="Sessions by Task Type"
    :data="chartData"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useDashboardDataStore } from '../stores/data';
import BaseChart from './BaseChart.vue';

const dataStore = useDashboardDataStore();

const chartData = computed(() => ({
  labels: dataStore.sessionsByTaskType.map((d) => d.label),
  datasets: [
    {
      data: dataStore.sessionsByTaskType.map((d) => d.value),
      backgroundColor: '#118DFF',
      borderRadius: 2,
    },
  ],
}));
</script>
