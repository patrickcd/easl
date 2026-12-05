<template>
  <BaseChart
    :key="dataStore.dataVersion"
    title="Sessions Delivered by Contract"
    :data="chartData"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useDashboardDataStore } from '../stores/data';
import BaseChart from './BaseChart.vue';

const dataStore = useDashboardDataStore();

const chartData = computed(() => ({
  labels: dataStore.sessionsByContract.map((d) => d.label),
  datasets: [
    {
      data: dataStore.sessionsByContract.map((d) => d.value),
      backgroundColor: '#118DFF',
      borderRadius: 2,
    },
  ],
}));
</script>
