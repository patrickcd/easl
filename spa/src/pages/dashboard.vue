<script setup lang="ts">
import { onMounted } from 'vue'
import DashboardBarChart from '~/components/dashboard/DashboardBarChart.vue'
import DashboardContractMatrix from '~/components/dashboard/DashboardContractMatrix.vue'
import DashboardFilters from '~/components/dashboard/DashboardFilters.vue'
import DashboardKpis from '~/components/dashboard/DashboardKpis.vue'
import PageTitle from '~/components/ui/PageTitle.vue'
import { useDashboardStore } from '~/stores/dashboard'
import { useProjectsStore } from '~/stores/projects'

const store = useDashboardStore()
const projectsStore = useProjectsStore()

onMounted(() => {
  void store.fetchOptions()
  void store.fetchAll()
  void projectsStore.fetchProjects()
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <PageTitle title="Dashboard" icon="TrendCharts" />

    <DashboardFilters />

    <el-alert
      v-if="store.error || store.optionsError"
      :title="store.error || store.optionsError"
      type="error"
      show-icon
      :closable="false"
    />

    <DashboardKpis />

    <div class="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <DashboardBarChart title="Task records by contract" :data="store.byContract" target-comparison />
      <DashboardBarChart title="Task records by clinician" :data="store.byClinician" />
      <DashboardBarChart title="Task records by task type" :data="store.byTaskType" />
    </div>

    <div class="grid grid-cols-1 gap-4 lg:grid-cols-5">
      <DashboardContractMatrix class="lg:col-span-3" />
      <DashboardBarChart
        class="lg:col-span-2"
        title="Task records by project"
        :data="store.byProject"
        target-comparison
      />
    </div>
  </div>
</template>
