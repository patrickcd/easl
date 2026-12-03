<template>
  <div class="chart-container">
    <div class="chart-title">{{ title }}</div>
    <canvas ref="canvasRef"></canvas>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch } from 'vue';
import { Chart, ChartData, ChartOptions } from 'chart.js';

const props = defineProps<{
  title: string;
  data: ChartData;
  options?: ChartOptions;
}>();

const canvasRef = ref<HTMLCanvasElement | null>(null);
let chart: Chart | null = null;

function createChart() {
  if (!canvasRef.value) return;

  const basePlugins = {
    legend: { display: false },
  };

  const defaults: ChartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    indexAxis: 'x',
    layout: {
      padding: { top: 24, right: 8, bottom: 4, left: 4 },
    },
    scales: {
      x: {
        ticks: {
          maxRotation: 90,
          minRotation: 90,
          autoSkip: false,
        },
        grid: { display: false },
      },
      y: {
        beginAtZero: true,
        grid: {
          color: '#e0e0e0',
        },
        ticks: {
          padding: 8,
        },
      },
    },
    plugins: { ...basePlugins, ...(props.options?.plugins || {}), tooltip: { enabled: true } } as any,
  };

  chart = new Chart(canvasRef.value, {
    type: 'bar',
    data: props.data,
    options: { ...defaults, ...props.options } as ChartOptions,
  });
}

onMounted(createChart);

onBeforeUnmount(() => {
  chart?.destroy();
});

watch(
  () => props.data,
  (newData) => {
    if (chart) {
      chart.data = newData;
      chart.update();
    }
  },
  { deep: true }
);
</script>

<style scoped>
.chart-container {
  border: 1px solid #81D4FA;
  border-radius: 6px;
  background: white;
  padding: 0.75rem;
  min-height: 320px;
  display: flex;
  flex-direction: column;
}

.chart-title {
  text-align: center;
  font-size: 0.8rem;
  font-weight: 700;
  color: #333;
  margin-bottom: 0.5rem;
}

canvas {
  flex: 1;
  min-height: 0;
}
</style>
