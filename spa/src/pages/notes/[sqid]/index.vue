<script setup lang="ts">
import { computed } from 'vue'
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

const route = useRoute('/notes/[sqid]/')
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
</script>

<template>
  <el-page-header class="mb-4" @back="router.push('/')">
    <template #content>
      <span class="inline-flex items-center gap-2">
        <AppIcon name="Document" />
        Case Note
      </span>
    </template>
    <template #extra>
      <el-button
        tag="a"
        :href="`/api/case-notes/${route.params.sqid}/export/`"
        type="primary"
      >
        Generate Word Document
      </el-button>
      <el-button @click="router.push(`/notes/${route.params.sqid}/edit`)">
        Edit
      </el-button>
    </template>
  </el-page-header>

  <el-alert v-if="error" type="error" :title="error" :closable="false" />
  <el-skeleton v-else-if="loading" :rows="6" animated />

  <template v-else-if="note">
    <el-card shadow="never" header="Case Note" class="mb-4">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="Created by">
          {{ note.author.full_name }}, {{ formatDateTime(note.timestamp) }}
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
    </el-card>

    <el-card shadow="never" header="Notes" class="mb-4">
      <el-tabs>
        <el-tab-pane label="Rendered">
          <!-- Content is sanitized markdown (see lib/markdown.ts). -->
          <!-- eslint-disable-next-line vue/no-v-html -->
          <div v-if="renderedContent" class="whitespace-pre-wrap" v-html="renderedContent" />
          <el-text v-else type="info">
            (no content)
          </el-text>
        </el-tab-pane>
        <el-tab-pane label="Plain text">
          <span class="whitespace-pre-wrap">{{ note.content }}</span>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <el-card v-if="note.clients?.length" shadow="never" header="Client(s)" class="mb-4">
      <div v-for="client in note.clients ?? []" :key="client.id">
        <RouterLink :to="clientUrl(client.sqid)">
          {{ client.display_name }}
        </RouterLink>
      </div>
    </el-card>

    <el-card v-if="note.project" shadow="never" header="Project" class="mb-4">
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
    </el-card>

    <el-card v-if="note.task_record" shadow="never" header="Linked Task" class="mb-4">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="Ref">
          <RouterLink :to="`/tasks/${note.task_record.sqid}`">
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
    </el-card>

    <el-card
      v-if="note.attachments?.length"
      shadow="never"
      header="Attachments"
    >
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
    </el-card>
  </template>
</template>
