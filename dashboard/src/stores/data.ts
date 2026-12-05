import { defineStore } from 'pinia';
import { ref, computed, watch } from 'vue';
import {
  easlwebApiDashboardSessionsByContract,
  easlwebApiDashboardSessionsByClinician,
  easlwebApiDashboardSessionsByTaskType,
  easlwebApiDashboardSessionsByProject,
  easlwebApiDashboardContractsMatrix,
} from '../client/sdk.gen';
import { useFiltersStore, type DashboardQueryParams } from './filters';

// Chart data types
export interface BarDataset {
  label: string;
  data: number[];
}

export interface LabelValue {
  label: string;
  value: number;
}

export const useDashboardDataStore = defineStore('dashboardData', () => {
  // Chart data — populated from API
  const sessionsByContract = ref<LabelValue[]>([]);
  const sessionsByClinician = ref<LabelValue[]>([]);
  const sessionsByTaskType = ref<LabelValue[]>([]);
  const sessionsByProject = ref<LabelValue[]>([]);
  const dataVersion = ref(0);

  // Table data — populated from API
  const contractTableData = ref<Array<{
    name: string;
    targetPerQtr: number | null;
    targetToDate: number | null;
    sessionsDelivered: number | null;
    expanded: boolean;
    _projects?: Array<{ name: string; target_per_quarter: number; target_to_date: number; sessions_delivered: number }>;
  }>>([]);

  // Map API NamedValue[] to LabelValue[]
  function mapNamedValues(items: Array<{ name: string; value: number }>): LabelValue[] {
    return items.map((item) => ({ label: item.name, value: item.value }));
  }

  // Fetch all chart data from API
  async function fetchChartData() {
    try {
      const filtersStore = useFiltersStore();
      const params = filtersStore.queryParams;

      const [contractRes, clinicianRes, taskTypeRes, projectRes, matrixRes] =
        await Promise.allSettled([
          easlwebApiDashboardSessionsByContract({ query: params as DashboardQueryParams }),
          easlwebApiDashboardSessionsByClinician({ query: params as DashboardQueryParams }),
          easlwebApiDashboardSessionsByTaskType({ query: params as DashboardQueryParams }),
          easlwebApiDashboardSessionsByProject({ query: params as DashboardQueryParams }),
          easlwebApiDashboardContractsMatrix({ query: params as DashboardQueryParams }),
        ]);

      if (contractRes.status === 'fulfilled' && contractRes.value.data) {
        sessionsByContract.value = mapNamedValues(contractRes.value.data.items);
      }

      if (clinicianRes.status === 'fulfilled' && clinicianRes.value.data) {
        sessionsByClinician.value = mapNamedValues(clinicianRes.value.data.items);
      }

      if (taskTypeRes.status === 'fulfilled' && taskTypeRes.value.data) {
        sessionsByTaskType.value = mapNamedValues(taskTypeRes.value.data.items);
      }

      if (projectRes.status === 'fulfilled' && projectRes.value.data) {
        sessionsByProject.value = mapNamedValues(projectRes.value.data.items);
      }

      if (matrixRes.status === 'fulfilled' && matrixRes.value.data) {
        const rows = matrixRes.value.data.rows;
        contractTableData.value = rows.map((row) => ({
          name: row.contract_name,
          targetPerQtr: row.target_per_quarter || null,
          targetToDate: row.target_to_date || null,
          sessionsDelivered: row.sessions_delivered || null,
          expanded: false,
          _projects: row.projects,
        }));
      }
    } catch (e) {
      console.error('Failed to fetch chart data:', e);
    } finally {
      dataVersion.value++;
    }
  }

  function toggleRow(index: number) {
    const row = contractTableData.value[index];
    if (row) {
      row.expanded = !row.expanded;
    }
  }

  const totals = computed(() => {
    const delivered = contractTableData.value
      .map((r) => r.sessionsDelivered ?? 0)
      .reduce((a, b) => a + b, 0);

    const targetQtr = contractTableData.value
      .filter((r) => r.targetPerQtr !== null)
      .map((r) => r.targetPerQtr! as number)
      .reduce((a, b) => a + b, 0);

    const targetToDate = contractTableData.value
      .filter((r) => r.targetToDate !== null)
      .map((r) => r.targetToDate! as number)
      .reduce((a, b) => a + b, 0);

    return { targetPerQtr: targetQtr, targetToDate, sessionsDelivered: delivered };
  });

  // Re-fetch when filters change (the filters store watches queryParams)
  watch(() => useFiltersStore().queryParams, () => {
    fetchChartData();
  }, { immediate: true });

  return {
    sessionsByContract,
    sessionsByClinician,
    sessionsByTaskType,
    sessionsByProject,
    dataVersion,
    contractTableData,
    toggleRow,
    totals,
  };
});
