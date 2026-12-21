<script setup lang="ts">
import { Clock, Download } from '@element-plus/icons-vue'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { easlwebApiNotesGetNote } from '~/client'
import { useDetail } from '~/composables/useDetail'
import {
  clientUrl,
  formatBytes,
  formatDateTime,
  interactionTypeLabel,
  noteCategoryLabel,
  projectUrl,
  sessionLabel,
  taskTypeLabel,
} from '~/lib/activity'
import { renderMarkdown } from '~/lib/markdown'
import { useProjectsStore } from '~/stores/projects'

const route = useRoute('/notes/ref/[sqid]/')
const router = useRouter()

const { data: note, loading, error } = useDetail(async () => {
  const result = await easlwebApiNotesGetNote<true>({
    path: { note_id: route.params.sqid },
  })
  return result.data
})

// Contract and lead practitioner live on the project record, not the note.
const projectsStore = useProjectsStore()
void projectsStore.fetchProjects()
const projectInfo = computed(() =>
  note.value?.project ? projectsStore.byId(note.value.project.id) : undefined,
)

const renderedContent = computed(() =>
  note.value?.content ? renderMarkdown(note.value.content) : '',
)

const showHistory = ref(false)
</script>

<template>
  <el-page-header style="margin-bottom: 2rem" @back="router.push('/')">
    <template #content>
      <span class="inline-flex items-center gap-2">
        <AppIcon name="Document" />
        Case Note
      </span>
    </template>
    <template #extra>
      <el-button
        tag="a"
        :icon="Download"
        :href="`/api/case-notes/${route.params.sqid}/export/`"
        type="primary"
      >
        Word Document
      </el-button>
      <el-button @click="router.push(`/notes/ref/${route.params.sqid}/edit`)">
        Edit
      </el-button>
      <!-- Icon-only keeps the header row within phone widths. -->
      <el-button
        :icon="Clock"
        title="Change history"
        aria-label="Change history"
        @click="showHistory = true"
      />
    </template>
  </el-page-header>

  <el-divider />

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <template v-else-if="note">
    <el-descriptions :column="1" border>
      <el-descriptions-item label="Created by">
        {{ note.author.full_name }}, {{ formatDateTime(note.timestamp) }}
      </el-descriptions-item>
      <el-descriptions-item v-if="note.last_updated_by" label="Last updated by">
        {{ note.last_updated_by.full_name }}
      </el-descriptions-item>
      <el-descriptions-item v-if="note.last_updated_at" label="Last updated at">
        {{ formatDateTime(note.last_updated_at) }}
      </el-descriptions-item>
      <el-descriptions-item label="Ref">
        {{ note.sqid }}
      </el-descriptions-item>
      <el-descriptions-item label="Category">
        <el-tag type="warning" size="small">
          {{ noteCategoryLabel(note.category) }}
        </el-tag>
      </el-descriptions-item>
    </el-descriptions>

    <h3>Notes</h3>

    <!-- Content is sanitized markdown (see lib/markdown.ts). The pale warm
         background matches the editor and marks the text as user-provided. -->
    <!-- eslint-disable vue/no-v-html -->
    <div
      v-if="renderedContent"
      style="margin-left: 1rem; padding-left: 1rem; border-left: 1px solid #444; color: #777"
      v-html="renderedContent"
    />
    <!-- eslint-enable vue/no-v-html -->
    <el-text v-else type="info">
      (no content)
    </el-text>

    <template v-if="note.clients?.length">
      <el-divider />
      <h3>Client(s)</h3>

      <ul v-for="client in note.clients ?? []" :key="client.id">
        <li>
          <RouterLink :to="clientUrl(client.sqid)">
            {{ client.display_name }}
          </RouterLink>
        </li>
      </ul>
    </template>

    <template v-if="note.project">
      <h3>Project</h3>

      <el-descriptions :column="1" border>
        <el-descriptions-item label="Project">
          <RouterLink :to="projectUrl(note.project.id)">
            {{ note.project.name }}
          </RouterLink>
        </el-descriptions-item>
        <el-descriptions-item label="Contract">
          {{ projectInfo?.contract_name ?? '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="Lead Practitioner">
          {{ projectInfo?.lead_practitioner?.full_name ?? '—' }}
        </el-descriptions-item>
      </el-descriptions>
    </template>

    <template v-if="note.task_record">
      <h3>Linked Task</h3>

      <el-descriptions :column="1" border>
        <el-descriptions-item label="Ref">
          <RouterLink :to="`/tasks/ref/${note.task_record.sqid}`">
            {{ note.task_record.sqid }}
          </RouterLink>
        </el-descriptions-item>
        <el-descriptions-item label="Date">
          {{ formatDateTime(note.task_record.date) }}
        </el-descriptions-item>
        <el-descriptions-item label="Type">
          {{ taskTypeLabel(note.task_record.task_type) }}
        </el-descriptions-item>
        <el-descriptions-item label="Interaction">
          {{ interactionTypeLabel(note.task_record.interaction_type) }}
        </el-descriptions-item>
        <el-descriptions-item v-if="note.task_record.details" label="Details">
          {{ note.task_record.details }}
        </el-descriptions-item>
        <el-descriptions-item v-if="note.task_record.sessions_taken" label="Sessions">
          {{ sessionLabel(note.task_record.sessions_taken) }}
        </el-descriptions-item>
      </el-descriptions>
    </template>

    <template v-if="note.attachments?.length">
      <h3>Attachments</h3>

      <el-table :data="note.attachments ?? []">
        <el-table-column prop="original_filename" label="Filename" min-width="200" />
        <el-table-column label="Description" min-width="160">
          <template #default="{ row }">
            {{ row.description || '—' }}
          </template>
        </el-table-column>
        <el-table-column label="Size" width="110">
          <template #default="{ row }">
            {{ formatBytes(row.size_bytes) }}
          </template>
        </el-table-column>
        <el-table-column label="Uploaded" width="200">
          <template #default="{ row }">
            {{ formatDateTime(row.uploaded_at) }}
          </template>
        </el-table-column>
        <el-table-column label="" width="110">
          <template #default="{ row }">
            <el-link :href="`/attachments/${row.id}/download/`" type="primary">
              Download
            </el-link>
          </template>
        </el-table-column>
      </el-table>
    </template>
  </template>

  <NoteHistoryDrawer v-model="showHistory" :note-sqid="route.params.sqid" />
</template>

<style scoped>
h3 {
  margin-top: 3rem;
}
</style>
