<script setup lang="ts">
import type { ChartDataset } from 'chart.js'
import type { NamedValue } from '~/client'
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
} from 'chart.js'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{
  title: string
  data: NamedValue[]
  targetComparison?: boolean
}>()

Chart.register(
  BarController,
  BarElement,
  CategoryScale,
  LineController,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
)

const canvasRef = ref<HTMLCanvasElement | null>(null)
let chart: Chart<'bar' | 'line'> | null = null

/** Read an Element Plus CSS custom property (with fallback) for theming. */
function cssVar(name: string, fallback: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback
}

onMounted(() => {
  if (!canvasRef.value)
    return
  const primaryColor = cssVar('--ep-color-primary', '#409eff')
  const datasets: ChartDataset<'bar' | 'line'>[] = [{
    type: 'bar',
    label: 'Task records',
    data: props.data.map(item => item.value),
    backgroundColor: (context) => {
      const target = props.data[context.dataIndex]?.target
      if (!props.targetComparison || target == null || target <= 0)
        return primaryColor
      const ratio = Number(context.raw) / target
      if (ratio > 1.1)
        return cssVar('--ep-color-success', '#67c23a')
      if (ratio >= 0.9)
        return cssVar('--ep-color-warning', '#e6a23c')
      return cssVar('--ep-color-danger', '#f56c6c')
    },
    borderRadius: 2,
  }]
  if (props.targetComparison) {
    datasets.push({
      type: 'line',
      label: 'Target',
      data: props.data.map(item => item.target ?? null),
      borderColor: cssVar('--ep-text-color-primary', '#303133'),
      backgroundColor: cssVar('--ep-text-color-primary', '#303133'),
      borderWidth: 2,
      pointRadius: 3,
      tension: 0,
    })
  }
  chart = new Chart<'bar' | 'line'>(canvasRef.value, {
    type: 'bar',
    data: {
      labels: props.data.map(item => item.name),
      datasets,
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
  const targetDataset = chart.data.datasets[1]
  if (targetDataset)
    targetDataset.data = props.data.map(item => item.target ?? null)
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
