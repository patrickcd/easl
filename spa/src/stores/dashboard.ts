import type { ContractMatrixRow, ContractOut, IdName, KpiData, NamedValue } from '~/client'
import { defineStore } from 'pinia'
import { computed, reactive, ref, watch } from 'vue'
import {
  easlwebApiContractsListContracts,
  easlwebApiDashboardContractsMatrix,
  easlwebApiDashboardDashboardKpis,
  easlwebApiDashboardFilterOptions,
  easlwebApiDashboardSessionsByClinician,
  easlwebApiDashboardSessionsByContract,
  easlwebApiDashboardSessionsByProject,
  easlwebApiDashboardSessionsByTaskType,
} from '~/client'
import { extractErrorMessage } from '~/lib/api'

/** Period/entity filters. `year` is always set; everything else is optional. */
export interface DashboardFilterState {
  year: number
  quarter: number | null
  month: number | null
  contractId: number | null
  projectId: number | null
  boroughId: number | null
  clinicianId: number | null
}

export const CURRENT_YEAR = new Date().getFullYear()

export const DEFAULT_DASHBOARD_FILTERS: DashboardFilterState = {
  year: CURRENT_YEAR,
  quarter: null,
  month: null,
  contractId: null,
  projectId: null,
  boroughId: null,
  clinicianId: null,
}

/**
 * Dashboard state: filter dropdown options (fetched once per session) and
 * the KPI/chart/matrix data, which is refetched whenever the filters change.
 * Only the most recent batch may write results, so rapid filter changes
 * never interleave out-of-order responses.
 */
export const useDashboardStore = defineStore('dashboard', () => {
  // --- Filters -------------------------------------------------------------
  const filters = reactive<DashboardFilterState>({ ...DEFAULT_DASHBOARD_FILTERS })

  /** Query params for the /api/dashboard/ endpoints (nulls omitted). */
  const queryParams = computed(() => ({
    year: filters.year,
    quarter: filters.quarter ?? undefined,
    month: filters.month ?? undefined,
    contract_id: filters.contractId ?? undefined,
    project_id: filters.projectId ?? undefined,
    borough_id: filters.boroughId ?? undefined,
    clinician_id: filters.clinicianId ?? undefined,
  }))

  function clearFilters() {
    Object.assign(filters, DEFAULT_DASHBOARD_FILTERS)
  }

  // --- Filter options (session cache) ---------------------------------------
  const contracts = ref<ContractOut[]>([])
  const boroughs = ref<IdName[]>([])
  const clinicians = ref<IdName[]>([])
  const optionsLoading = ref(false)
  const optionsLoaded = ref(false)
  const optionsError = ref('')

  /**
   * Load the dropdown options once; later calls are cache hits (no request)
   * unless `force` is set. Consumers bind reactively instead of awaiting.
   */
  async function fetchOptions(force = false): Promise<void> {
    if (optionsLoading.value || (optionsLoaded.value && !force))
      return
    optionsLoading.value = true
    optionsError.value = ''
    try {
      const [contractResult, optionResult] = await Promise.all([
        easlwebApiContractsListContracts<true>(),
        easlwebApiDashboardFilterOptions<true>(),
      ])
      contracts.value = contractResult.data
      boroughs.value = optionResult.data.boroughs
      clinicians.value = optionResult.data.clinicians
      optionsLoaded.value = true
    }
    catch (err) {
      optionsError.value = extractErrorMessage(err)
    }
    finally {
      optionsLoading.value = false
    }
  }

  // --- Dashboard data (refetched on every filter change) ---------------------
  const kpis = ref<KpiData | null>(null)
  const byContract = ref<NamedValue[]>([])
  const byClinician = ref<NamedValue[]>([])
  const byTaskType = ref<NamedValue[]>([])
  const byProject = ref<NamedValue[]>([])
  const matrix = ref<ContractMatrixRow[]>([])
  const loading = ref(false)
  const loaded = ref(false)
  const error = ref('')

  let latestRequest = 0

  async function fetchAll(): Promise<void> {
    const requestId = ++latestRequest
    loading.value = true
    error.value = ''

    const query = queryParams.value
    const [kpiRes, contractRes, clinicianRes, taskTypeRes, projectRes, matrixRes]
      = await Promise.all([
        easlwebApiDashboardDashboardKpis({ query }),
        easlwebApiDashboardSessionsByContract({ query }),
        easlwebApiDashboardSessionsByClinician({ query }),
        easlwebApiDashboardSessionsByTaskType({ query }),
        easlwebApiDashboardSessionsByProject({ query }),
        easlwebApiDashboardContractsMatrix({ query }),
      ])

    if (requestId !== latestRequest)
      return // a newer filter change superseded this batch

    const failed = [kpiRes, contractRes, clinicianRes, taskTypeRes, projectRes, matrixRes]
      .find(result => result.error)
    error.value = failed ? extractErrorMessage(failed.error) : ''

    kpis.value = kpiRes.data ?? null
    byContract.value = contractRes.data?.items ?? []
    byClinician.value = clinicianRes.data?.items ?? []
    byTaskType.value = taskTypeRes.data?.items ?? []
    byProject.value = projectRes.data?.items ?? []
    matrix.value = matrixRes.data?.rows ?? []
    loading.value = false
    loaded.value = true
  }

  /** Refetch the data whenever any filter changes. */
  watch(filters, () => {
    void fetchAll()
  })

  return {
    filters,
    queryParams,
    clearFilters,
    contracts,
    boroughs,
    clinicians,
    optionsLoading,
    optionsLoaded,
    optionsError,
    fetchOptions,
    kpis,
    byContract,
    byClinician,
    byTaskType,
    byProject,
    matrix,
    loading,
    loaded,
    error,
    fetchAll,
  }
})
