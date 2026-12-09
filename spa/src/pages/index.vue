<script setup lang="ts">
import type { ActivityType } from '~/lib/activity'
import { Document, Iphone, Timer } from '@element-plus/icons-vue'
import { storeToRefs } from 'pinia'
import { onMounted, reactive, ref } from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import ActivityList from '~/components/activity/ActivityList.vue'
import { useActivityFeed } from '~/composables/useActivityFeed'
import {
  DEFAULT_ACTIVITY_FILTERS,
  filterDetailsOpen,
  filtersEqual,
  filtersToQuery,
  INTERACTION_TYPES,
  NOTE_CATEGORIES,
  queryToFilters,
  searchPanelOpen,
  TASK_TYPES,
} from '~/lib/activity'
import { useProjectsStore } from '~/stores/projects'

const route = useRoute()
const router = useRouter()
const { activities, loading, error, fetchActivities } = useActivityFeed()

// Project options for the filter dropdown — served from the shared,
// session-cached Pinia store.
const projectsStore = useProjectsStore()
const { projects } = storeToRefs(projectsStore)

// Filter state is seeded from the URL and pushed back to it on every
// apply, mirroring the htmx `hx-push-url` behaviour of the Django page so
// filtered views stay shareable and the back button keeps working.
const filters = reactive(queryToFilters(route.query))
const showPanel = ref(searchPanelOpen(route.query))
const openSections = ref<string[]>(filterDetailsOpen(route.query) ? ['filters'] : [])

onMounted(() => {
  void fetchActivities(filters)
  void projectsStore.fetchProjects()
})

/** Re-apply filters when the query changes (e.g. browser back/forward). */
onBeforeRouteUpdate((to) => {
  const incoming = queryToFilters(to.query)
  if (!filtersEqual(incoming, filters)) {
    Object.assign(filters, incoming)
    void fetchActivities(filters)
  }
})

async function applyFilters() {
  await router.push({ query: filtersToQuery(filters) })
  void fetchActivities(filters)
}

function setType(value: string | number | boolean | undefined) {
  const type: ActivityType = value === 'task' || value === 'note' ? value : ''
  filters.type = type
  // Type-conditional filters only make sense for their record type — clear
  // stale values, like the Django form does by re-rendering its controls.
  if (type !== 'task') {
    filters.taskType = ''
    filters.interactionType = ''
  }
  if (type !== 'note')
    filters.noteCategory = ''
  void applyFilters()
}

function setMine(value: string | number | boolean | undefined) {
  filters.mine = Boolean(value)
  void applyFilters()
}

function setProject(value: unknown) {
  filters.project = typeof value === 'number' ? value : null
}

function setDateFrom(value: unknown) {
  filters.dateFrom = typeof value === 'string' ? value : ''
}

function setDateTo(value: unknown) {
  filters.dateTo = typeof value === 'string' ? value : ''
}

async function cancelFilters() {
  // Reset everything but the my/all scope, like the Django Cancel link
  // which keeps `mode` and hides the panel.
  const keepMine = filters.mine
  Object.assign(filters, DEFAULT_ACTIVITY_FILTERS, { mine: keepMine })
  showPanel.value = false
  openSections.value = []
  await router.push({ query: filtersToQuery(filters) })
  void fetchActivities(filters)
}
</script>

<template>
  <section>
    <h1>
      EASL
    </h1>

    <el-row class="quick-actions" style="margin-bottom: 1.5rem" justify="space-evenly">
      <el-col :span="6" :xs="24">
        <el-button type="info" :icon="Document" @click="router.push('/notes/new')">
          New Case Note
        </el-button>
      </el-col>
      <el-col :span="6" :xs="24">
        <el-button type="info" :icon="Timer" @click="router.push('/tasks/new')">
          Log Task
        </el-button>
      </el-col>
      <el-col :span="6" :xs="24">
        <!-- Django-served field app — plain link, not a router push. -->
        <el-button type="info" tag="a" :icon="Iphone" href="/field/">
          Mobile App
        </el-button>
      </el-col>
    </el-row>
    <el-row>
      <el-col :span="8">
        <el-switch
          :model-value="filters.mine"
          active-text="My Activity"
          inactive-text="All Activity"
          style="margin-bottom: 0.5rem"
          @update:model-value="setMine"
        />
      </el-col>
    </el-row>

    <el-card v-show="showPanel" class="mb-4" shadow="never">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="flex flex-wrap items-center gap-2">
          <el-input
            v-model="filters.q"
            class="min-w-60 flex-1"
            placeholder="Search task details and case note content…"
            clearable
            @clear="applyFilters"
          >
            <template #prefix>
              <AppIcon name="Search" />
            </template>
          </el-input>
          <el-button type="primary" native-type="submit">
            Search
          </el-button>
          <el-button @click="cancelFilters">
            Cancel
          </el-button>
        </div>

        <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
          <el-radio-group :model-value="filters.type" @update:model-value="setType">
            <el-radio-button value="">
              All
            </el-radio-button>
            <el-radio-button value="task">
              Tasks
            </el-radio-button>
            <el-radio-button value="note">
              Case Notes
            </el-radio-button>
          </el-radio-group>
        </div>

        <el-collapse v-model="openSections" class="mt-3">
          <el-collapse-item title="Filter" name="filters">
            <div class="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
              <el-form-item label="Project">
                <el-select
                  :model-value="filters.project ?? undefined"
                  class="w-full"
                  placeholder="All projects"
                  clearable
                  filterable
                  @update:model-value="setProject"
                >
                  <el-option
                    v-for="project in projects"
                    :key="project.id"
                    :label="project.name"
                    :value="project.id"
                  />
                </el-select>
              </el-form-item>
              <el-form-item label="From date">
                <el-date-picker
                  :model-value="filters.dateFrom || undefined"
                  type="date"
                  value-format="YYYY-MM-DD"
                  placeholder="From date"
                  class="w-full"
                  @update:model-value="setDateFrom"
                />
              </el-form-item>
              <el-form-item label="To date">
                <el-date-picker
                  :model-value="filters.dateTo || undefined"
                  type="date"
                  value-format="YYYY-MM-DD"
                  placeholder="To date"
                  class="w-full"
                  @update:model-value="setDateTo"
                />
              </el-form-item>
              <template v-if="filters.type === 'task'">
                <el-form-item label="Task type">
                  <el-select v-model="filters.taskType" class="w-full">
                    <el-option label="All task types" value="" />
                    <el-option
                      v-for="taskType in TASK_TYPES"
                      :key="taskType.value"
                      :label="taskType.label"
                      :value="taskType.value"
                    />
                  </el-select>
                </el-form-item>
                <el-form-item label="Interaction type">
                  <el-select v-model="filters.interactionType" class="w-full">
                    <el-option label="All interaction types" value="" />
                    <el-option
                      v-for="interactionType in INTERACTION_TYPES"
                      :key="interactionType.value"
                      :label="interactionType.label"
                      :value="interactionType.value"
                    />
                  </el-select>
                </el-form-item>
              </template>
              <el-form-item v-else-if="filters.type === 'note'" label="Case note category">
                <el-select v-model="filters.noteCategory" class="w-full">
                  <el-option label="All note categories" value="" />
                  <el-option
                    v-for="category in NOTE_CATEGORIES"
                    :key="category.value"
                    :label="category.label"
                    :value="category.value"
                  />
                </el-select>
              </el-form-item>
            </div>
            <el-button type="primary" size="small" native-type="submit">
              Apply filters
            </el-button>
          </el-collapse-item>
        </el-collapse>
      </el-form>
    </el-card>

    <ActivityList
      :activities="activities"
      :loading="loading"
      :error="error"
      toggle-search
      @toggle-search="showPanel = !showPanel"
    />
  </section>
</template>

<style scoped>
/* Small screens: the three quick-action buttons stack full-width. */
@media (max-width: 767px) {
  .quick-actions .ep-col + .ep-col {
    margin-top: 8px;
  }

  .quick-actions .ep-button {
    width: 100%;
  }
}
</style>
