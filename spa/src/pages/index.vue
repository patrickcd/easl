<script setup lang="ts">
import { Document, Timer } from '@element-plus/icons-vue'
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useProjectsStore } from '~/stores/projects'

// Issue #35: staff orientate their work via projects — the home page is
// the project list and the first navigation is into a project. The
// previous activity-stream home lives on at /timeline.
const router = useRouter()
const projectsStore = useProjectsStore()

onMounted(() => {
  void projectsStore.fetchProjects()
})
</script>

<template>
  <section>
    <h1>
      Home
    </h1>

    <el-row class="quick-actions" style="margin-bottom: 1.5rem" justify="space-evenly">
      <el-col :span="6" :xs="24">
        <el-button type="info" :icon="Document" @click="router.push('/notes/new')">
          New Case Note
        </el-button>
      </el-col>
      <el-col :span="6" :xs="24">
        <el-button type="warning" :icon="Timer" @click="router.push('/tasks/new')">
          Log Task
        </el-button>
      </el-col>
    </el-row>

    <h2>Projects</h2>

    <el-alert v-if="projectsStore.error" type="error" :title="projectsStore.error" :closable="false" />
    <template v-else-if="projectsStore.loading && !projectsStore.loaded">
      <el-skeleton :rows="4" animated />
    </template>
    <el-empty
      v-else-if="projectsStore.projects.length === 0"
      description="No projects yet"
    />
    <el-row v-else :gutter="16">
      <el-col
        v-for="project in projectsStore.projects"
        :key="project.id"
        :span="8"
        :xs="24"
        class="mb-4"
      >
        <!-- A real link, not a click handler: middle-click / new tab and
             keyboard navigation keep working. -->
        <RouterLink class="project-card-link" :to="`/projects/${project.id}`">
          <el-card shadow="hover" class="project-card">
            <div class="project-card__name">
              {{ project.name }}
            </div>
            <div class="project-card__meta">
              {{ project.contract_name || 'No contract' }}
            </div>
            <div v-if="project.lead_practitioner" class="project-card__meta">
              Lead: {{ project.lead_practitioner.full_name }}
            </div>
          </el-card>
        </RouterLink>
      </el-col>
    </el-row>
  </section>
</template>

<style scoped>
/* Small screens: the quick-action buttons stack full-width. */
@media (max-width: 767px) {
  .quick-actions .ep-col + .ep-col {
    margin-top: 8px;
  }

  .quick-actions .ep-button {
    width: 100%;
  }
}

/* The card link fills the column; strip the anchor chrome so the el-card
   styling reads through. */
.project-card-link {
  display: block;
  height: 100%;
  color: inherit;
  text-decoration: none;
}

.project-card {
  height: 100%;
}

.project-card__name {
  font-weight: 600;
  margin-bottom: 0.35rem;
}

.project-card__meta {
  font-size: 0.85rem;
  color: var(--ep-text-color-secondary);
}
</style>
