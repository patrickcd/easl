<script setup lang="ts">
import type { DashboardFilterState } from '~/stores/dashboard'
import { storeToRefs } from 'pinia'
import { computed } from 'vue'
import { CURRENT_YEAR, useDashboardStore } from '~/stores/dashboard'
import { useProjectsStore } from '~/stores/projects'

const store = useDashboardStore()
const projectsStore = useProjectsStore()
const { projects } = storeToRefs(projectsStore)

const YEARS = [CURRENT_YEAR - 2, CURRENT_YEAR - 1, CURRENT_YEAR]
const QUARTERS = [1, 2, 3, 4].map(q => ({ value: q, label: `Q${q}` }))
const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
].map((label, i) => ({ value: i + 1, label }))

/**
 * Two-way binding for an optional numeric filter. el-select's clear button
 * emits '' / undefined rather than null — normalise both to null so the
 * query builder omits the parameter.
 */
function boundSelect(key: Exclude<keyof DashboardFilterState, 'year'>) {
  return computed({
    get: () => store.filters[key],
    set: (value: number | '' | undefined | null) => {
      store.filters[key] = typeof value === 'number' && Number.isFinite(value) ? value : null
    },
  })
}

const year = computed({
  get: () => store.filters.year,
  set: (value: number | '' | undefined | null) => {
    store.filters.year = typeof value === 'number' && Number.isFinite(value) ? value : CURRENT_YEAR
  },
})

const quarter = boundSelect('quarter')
const month = boundSelect('month')
const contractId = boundSelect('contractId')
const projectId = boundSelect('projectId')
const boroughId = boundSelect('boroughId')
const clinicianId = boundSelect('clinicianId')
</script>

<template>
  <el-form :inline="true">
    <el-form-item label="Year">
      <el-select v-model="year" class="w-24">
        <el-option v-for="y in YEARS" :key="y" :label="String(y)" :value="y" />
      </el-select>
    </el-form-item>
    <el-form-item label="Quarter">
      <el-select v-model="quarter" class="w-28" clearable placeholder="All">
        <el-option v-for="q in QUARTERS" :key="q.value" :label="q.label" :value="q.value" />
      </el-select>
    </el-form-item>
    <el-form-item label="Month">
      <el-select v-model="month" class="w-36" clearable placeholder="All" filterable>
        <el-option v-for="m in MONTHS" :key="m.value" :label="m.label" :value="m.value" />
      </el-select>
    </el-form-item>
    <el-form-item label="Contract">
      <el-select
        v-model="contractId"
        class="w-52"
        clearable
        filterable
        placeholder="All"
        :loading="store.optionsLoading"
      >
        <el-option v-for="c in store.contracts" :key="c.id" :label="c.name" :value="c.id" />
      </el-select>
    </el-form-item>
    <el-form-item label="Project">
      <el-select
        v-model="projectId"
        class="w-52"
        clearable
        filterable
        placeholder="All"
        :loading="store.optionsLoading || projectsStore.loading"
      >
        <el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" />
      </el-select>
    </el-form-item>
    <el-form-item label="Borough">
      <el-select
        v-model="boroughId"
        class="w-40"
        clearable
        filterable
        placeholder="All"
        :loading="store.optionsLoading"
      >
        <el-option v-for="b in store.boroughs" :key="b.id" :label="b.name" :value="b.id" />
      </el-select>
    </el-form-item>
    <el-form-item label="Clinician">
      <el-select
        v-model="clinicianId"
        class="w-48"
        clearable
        filterable
        placeholder="All"
        :loading="store.optionsLoading"
      >
        <el-option v-for="c in store.clinicians" :key="c.id" :label="c.name" :value="c.id" />
      </el-select>
    </el-form-item>
    <el-form-item>
      <el-button :disabled="store.loading" @click="store.clearFilters()">
        Clear filters
      </el-button>
    </el-form-item>
  </el-form>
</template>
