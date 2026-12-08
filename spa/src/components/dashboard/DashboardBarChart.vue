<script setup lang="ts">
import type { NamedValue } from '~/client'
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  LinearScale,
  Tooltip,
} from 'chart.js'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{
  title: string
  data: NamedValue[]
}>()

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip)

const canvasRef = ref<HTMLCanvasElement | null>(null)
let chart: Chart | null = null

/** Read an Element Plus CSS custom property (with fallback) for theming. */
function cssVar(name: string, fallback: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback
}

onMounted(() => {
  if (!canvasRef.value)
    return
  chart = new Chart(canvasRef.value, {
    type: 'bar',
    data: {
      labels: props.data.map(item => item.name),
      datasets: [{
        data: props.data.map(item => item.value),
        backgroundColor: cssVar('--ep-color-primary', '#409eff'),
        borderRadius: 2,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      indexAxis: 'x',
      scales: {
        x: {
          ticks: {
            maxRotation: 90,
            minRotation: 90,
            autoSkip: false,
            color: cssVar('--ep-text-color-secondary', '#909399'),
          },
          grid: { display: false },
        },
        y: {
          beginAtZero: true,
          grid: { color: cssVar('--ep-border-color-lighter', '#e4e7ed') },
          ticks: {
            padding: 8,
            color: cssVar('--ep-text-color-secondary', '#909399'),
          },
        },
      },
      plugins: {
        tooltip: { enabled: true },
      },
    },
  })
})

/** The store replaces the data array on every fetch — mirror it into the chart. */
watch(() => props.data, () => {
  if (!chart)
    return
  chart.data.labels = props.data.map(item => item.name)
  const dataset = chart.data.datasets[0]
  if (dataset)
    dataset.data = props.data.map(item => item.value)
  chart.update()
})

onBeforeUnmount(() => {
  chart?.destroy()
})
</script>

<template>
  <el-card shadow="never" class="w-full">
    <template #header>
      <span class="text-sm font-bold">{{ title }}</span>
    </template>
    <div class="relative h-72">
      <canvas ref="canvasRef" />
    </div>
  </el-card>
</template>
