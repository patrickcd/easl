import { defineStore } from 'pinia';
import { ref, computed, watch } from 'vue';
import {
  easlwebApiDashboardDashboardKpis,
  easlwebApiProjectsListProjects,
  easlwebApiClientsSearchClients,
  easlwebApiTasksListTasks,
} from '../client/sdk.gen';

export interface DashboardQueryParams {
  year: number;
  quarter?: number | null;
  month?: number | null;
  contract_id?: number | null;
  project_id?: number | null;
  borough_id?: number | null;
  clinician_id?: number | null;
  target_id?: number | null;
}

export interface FilterState {
  year: string;
  quarter: string;
  month: string;
  contract: string;
  project: string;
  borough: string;
  clinician: string;
  targets: string;
}

export interface KPIData {
  sessionsDelivered?: number;
  targetSessions?: number;
  targetPerQuarter?: number;
  totalContracts?: number;
  totalProjects?: number;
}

export const useFiltersStore = defineStore('filters', () => {
  const state = ref<FilterState>({
    year: '2026',
    quarter: '',
    month: '',
    contract: '',
    project: '',
    borough: '',
    clinician: '',
    targets: '',
  });

  // Filter dropdown options (populated from API)
  const contractOptions = ref<string[]>([]);
  const projectOptions = ref<string[]>([]);
  const boroughOptions = ref<string[]>([]);
  const clinicianOptions = ref<string[]>([]);
  const targetOptions = ref<string[]>([]);

  // Loading state for filter options
  const loadingOptions = ref(false);

  const kpiData = ref<KPIData | null>(null);

  // Derived: active filters (non-empty)
  const activeFilters = computed(() => {
    const filters: Record<string, string> = {};
    for (const [key, value] of Object.entries(state.value)) {
      if (value) filters[key] = value;
    }
    return filters;
  });

  function setFilter(key: keyof FilterState, value: string) {
    state.value[key] = value;
  }

  function clearFilter(key: keyof FilterState) {
    state.value[key] = '';
  }

  function clearAll() {
    state.value = {
      year: '2026',
      quarter: '',
      month: '',
      contract: '',
      project: '',
      borough: '',
      clinician: '',
      targets: '',
    };
    kpiData.value = null;
  }

  // Build query params from active filters
  const queryParams = computed<DashboardQueryParams>(() => {
    const params: DashboardQueryParams = {
      year: parseInt(state.value.year, 10) || 2026,
    };
    if (state.value.quarter) {
      const qNum = parseInt(state.value.quarter.replace('Q', ''), 10);
      if (!isNaN(qNum)) params.quarter = qNum;
    }
    if (state.value.month) {
      const months: Record<string, number> = {
        january: 1, february: 2, march: 3, april: 4, may: 5, june: 6,
        july: 7, august: 8, september: 9, october: 10, november: 11, december: 12,
      };
      params.month = months[state.value.month.toLowerCase()];
    }
    return params;
  });

  // Fetch filter dropdown options from API
  async function fetchFilterOptions() {
    loadingOptions.value = true;
    try {
      const [projectsRes, clientsRes, tasksRes] = await Promise.allSettled([
        easlwebApiProjectsListProjects(),
        easlwebApiClientsSearchClients(),
        easlwebApiTasksListTasks(),
      ]);

      // Projects -> contract + project options
      if (projectsRes.status === 'fulfilled' && projectsRes.value.data) {
        const projects = projectsRes.value.data;
        projectOptions.value = projects.map((p) => p.name);
        // Derive contracts from unique project contracts
        const contracts = [...new Set(
          projects.map((p) => p.contract_name).filter(Boolean) as string[],
        )];
        contractOptions.value = contracts;
      }

      // Clients -> borough + clinician options
      if (clientsRes.status === 'fulfilled' && clientsRes.value.data) {
        const clients = clientsRes.value.data;
        boroughOptions.value = [...new Set(
          clients.map((c) => c.borough_name).filter(Boolean) as string[],
        )];
        clinicianOptions.value = [...new Set(
          clients.map((c) => c.display_name).filter(Boolean) as string[],
        )];
      }

      // Tasks can also contribute clinician/staff names
      if (tasksRes.status === 'fulfilled' && tasksRes.value.data) {
        const taskStaff = tasksRes.value.data
          .map((t) => t.staff.full_name)
          .filter(Boolean) as string[];
        const combined = new Set([...clinicianOptions.value, ...taskStaff]);
        clinicianOptions.value = [...combined];
      }
    } catch (e) {
      console.error('Failed to fetch filter options:', e);
    } finally {
      loadingOptions.value = false;
    }
  }

  // Fetch dashboard data from API
  async function fetchDashboardData() {
    try {
      const params = queryParams.value;
      const response = await easlwebApiDashboardDashboardKpis({ query: params });

      if (response.data) {
        kpiData.value = {
          sessionsDelivered: response.data.total_sessions_delivered,
          targetSessions: response.data.target_sessions_to_date,
          targetPerQuarter: response.data.target_per_quarter,
          totalContracts: response.data.total_contracts,
          totalProjects: response.data.total_projects,
        };
      }
    } catch (e) {
      console.error('Failed to fetch dashboard data:', e);
      kpiData.value = null;
    }
  }

  // Re-fetch when filters change
  watch(queryParams, () => {
    fetchDashboardData();
  }, { immediate: true });

  // Initial load of filter options
  fetchFilterOptions();

  return {
    state,
    kpiData,
    activeFilters,
    queryParams,
    contractOptions,
    projectOptions,
    boroughOptions,
    clinicianOptions,
    targetOptions,
    loadingOptions,
    setFilter,
    clearFilter,
    clearAll,
    fetchDashboardData,
  };
});
