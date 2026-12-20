<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NOTE_CATEGORIES } from '~/lib/activity'

/**
 * UI-only mockup for a meeting-centric case notes editor.
 *
 * Goal: prove the UX for the workflow "we worked on Project X and discussed
 * 5 people related to that project" before committing to the back-end change
 * from CaseNote.clients (M2M) to a single client foreign key.
 *
 * This page is intentionally not wired to the API. It uses local mock data
 * and console-logs the payload that a real implementation would send.
 */

const router = useRouter()

// ---------------------------------------------------------------------------
// Mock reference data (would come from the API in production)
// ---------------------------------------------------------------------------

interface MockProject {
  id: number
  name: string
}

interface MockClient {
  id: number
  display_name: string
}

interface MockTask {
  id: number
  label: string
}

const MOCK_PROJECTS: MockProject[] = [
  { id: 1, name: 'Street Outreach Service' },
  { id: 2, name: 'Housing Navigator Pilot' },
  { id: 3, name: 'Clinical Drop-in' },
]

const MOCK_TASKS: MockTask[] = [
  { id: 101, label: 'Reflective Practice — 12 Mar 2025, 09:30' },
  { id: 102, label: 'F2F Outreach — 12 Mar 2025, 14:00' },
]

const MOCK_CLIENTS = ref<MockClient[]>([
  { id: 1, display_name: 'John Doe (aka JD)' },
  { id: 2, display_name: 'Jane Roe (aka Tiny)' },
  { id: 3, display_name: 'Malik Hassan' },
  { id: 4, display_name: 'Sarah Okafor' },
])

// ---------------------------------------------------------------------------
// Meeting context
// ---------------------------------------------------------------------------

const meeting = reactive({
  projectId: null as number | null,
  date: new Date().toISOString().slice(0, 16),
  category: 'GENERAL',
  taskRecordId: null as number | null,
})

const sharedMinutes = ref('')

// ---------------------------------------------------------------------------
// Client selection + quick create
// ---------------------------------------------------------------------------

const selectedClientIds = ref<number[]>([])
const clientQuery = ref('')
const showCreateClient = ref(false)
const newClientName = ref('')

const selectedClients = computed(() =>
  selectedClientIds.value
    .map(id => MOCK_CLIENTS.value.find(c => c.id === id))
    .filter((c): c is MockClient => c !== undefined),
)

const filteredClients = computed(() => {
  const q = clientQuery.value.trim().toLowerCase()
  if (!q)
    return []
  return MOCK_CLIENTS.value.filter(
    c =>
      c.display_name.toLowerCase().includes(q)
      && !selectedClientIds.value.includes(c.id),
  )
})

function addClient(id: number) {
  if (!selectedClientIds.value.includes(id))
    selectedClientIds.value.push(id)
  clientQuery.value = ''
}

const perClientNotes = reactive<Record<number, ClientNoteDraft>>({})

function removeClient(id: number) {
  selectedClientIds.value = selectedClientIds.value.filter(cid => cid !== id)
  delete perClientNotes[id]
}

function openCreateClient() {
  newClientName.value = clientQuery.value.trim()
  showCreateClient.value = true
}

function createClient() {
  const name = newClientName.value.trim()
  if (!name)
    return
  const nextId = Math.max(...MOCK_CLIENTS.value.map(c => c.id), 0) + 1
  const created: MockClient = { id: nextId, display_name: name }
  MOCK_CLIENTS.value.push(created)
  selectedClientIds.value.push(created.id)
  showCreateClient.value = false
  newClientName.value = ''
  clientQuery.value = ''
  ElMessage.success(`Created ${created.display_name}`)
}

// ---------------------------------------------------------------------------
// Per-client notes
// ---------------------------------------------------------------------------

interface ClientNoteDraft {
  category: string
  content: string
}

function noteFor(clientId: number): ClientNoteDraft {
  if (!perClientNotes[clientId]) {
    perClientNotes[clientId] = {
      category: meeting.category,
      content: '',
    }
  }
  return perClientNotes[clientId]
}

function applySharedToAll() {
  const text = sharedMinutes.value.trim()
  if (!text)
    return
  for (const client of selectedClients.value) {
    const note = noteFor(client.id)
    note.content = note.content.trim()
      ? `${note.content}\n\n${text}`
      : text
  }
}

// ---------------------------------------------------------------------------
// Save preview
// ---------------------------------------------------------------------------

const saving = ref(false)

const payloadPreview = computed(() =>
  selectedClients.value.map(client => ({
    project_id: meeting.projectId,
    date: meeting.date,
    task_record_id: meeting.taskRecordId,
    client_id: client.id,
    category: noteFor(client.id).category,
    content: noteFor(client.id).content,
  })),
)

function saveAll() {
  saving.value = true
  // eslint-disable-next-line no-console
  console.log('Would create these per-client notes:', payloadPreview.value)
  setTimeout(() => {
    saving.value = false
    ElMessage.success(`Created ${payloadPreview.value.length} case notes`)
  }, 600)
}
</script>

<template>
  <el-page-header content="Meeting Case Notes (mockup)" class="mb-4" @back="router.push('/')">
    <template #extra>
      <el-tag type="warning">
        UX prototype — not saved
      </el-tag>
    </template>
  </el-page-header>

  <el-alert
    type="info"
    :closable="false"
    class="mb-4"
    title="Design concept"
    description="This screen lets you capture one meeting and then write a separate case note for each client discussed. The shared context (project, date, linked task) is entered once; each client's note can be tailored individually."
  />

  <!-- Meeting context -->
  <el-card shadow="never" header="Meeting context" class="mb-4">
    <el-form label-position="left" label-width="120px">
      <el-row :gutter="16">
        <el-col :xs="24" :md="12">
          <el-form-item label="Project">
            <el-select v-model="meeting.projectId" placeholder="Choose project" clearable filterable class="w-full">
              <el-option
                v-for="project in MOCK_PROJECTS"
                :key="project.id"
                :label="project.name"
                :value="project.id"
              />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="12">
          <el-form-item label="Date / time">
            <el-date-picker
              v-model="meeting.date"
              type="datetime"
              placeholder="When was the meeting?"
              class="w-full"
            />
          </el-form-item>
        </el-col>
      </el-row>

      <el-row :gutter="16">
        <el-col :xs="24" :md="12">
          <el-form-item label="Default category">
            <el-select v-model="meeting.category" class="w-full">
              <el-option
                v-for="category in NOTE_CATEGORIES"
                :key="category.value"
                :label="category.label"
                :value="category.value"
              />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="12">
          <el-form-item label="Linked task">
            <el-select v-model="meeting.taskRecordId" placeholder="Optional linked task" clearable filterable class="w-full">
              <el-option
                v-for="task in MOCK_TASKS"
                :key="task.id"
                :label="task.label"
                :value="task.id"
              />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>
    </el-form>
  </el-card>

  <!-- Clients -->
  <el-card shadow="never" header="Clients discussed" class="mb-4">
    <div class="mb-4 flex flex-wrap items-center gap-2">
      <el-tag
        v-for="client in selectedClients"
        :key="client.id"
        closable
        type="primary"
        @close="removeClient(client.id)"
      >
        {{ client.display_name }}
      </el-tag>
    </div>

    <div class="flex items-center gap-2">
      <el-input
        v-model="clientQuery"
        placeholder="Search by name or alias…"
        clearable
        style="width: 260px"
        @keyup.enter="filteredClients.length === 1 && addClient(filteredClients[0].id)"
      />
      <el-button
        v-if="clientQuery && !filteredClients.length"
        type="primary"
        link
        @click="openCreateClient"
      >
        Create '{{ clientQuery }}'
      </el-button>
    </div>

    <el-card v-if="filteredClients.length" shadow="never" class="mt-2" body-style="padding: 0.5rem">
      <div class="flex flex-wrap gap-2">
        <el-button
          v-for="client in filteredClients"
          :key="client.id"
          size="small"
          @click="addClient(client.id)"
        >
          + {{ client.display_name }}
        </el-button>
      </div>
    </el-card>

    <el-alert v-if="!selectedClientIds.length" type="warning" :closable="false" class="mt-4" title="Select at least one client to write notes." />
  </el-card>

  <!-- Shared minutes -->
  <el-card shadow="never" header="Shared minutes (optional)" class="mb-4">
    <el-input
      v-model="sharedMinutes"
      type="textarea"
      :rows="4"
      placeholder="Points that apply to everyone in the meeting — e.g. location, attendees, overall outcomes."
    />
    <div class="mt-2">
      <el-button :disabled="!sharedMinutes.trim() || !selectedClientIds.length" @click="applySharedToAll">
        Insert into every client note
      </el-button>
    </div>
  </el-card>

  <!-- Per-client note cards -->
  <template v-if="selectedClients.length">
    <h3 class="mb-3 text-lg font-medium">
      Notes per client
    </h3>

    <el-row :gutter="16">
      <el-col
        v-for="client in selectedClients"
        :key="client.id"
        :xs="24"
        :md="12"
        :lg="8"
        class="mb-4"
      >
        <el-card shadow="never" :header="client.display_name">
          <el-form label-position="top">
            <el-form-item label="Category">
              <el-select v-model="noteFor(client.id).category" class="w-full">
                <el-option
                  v-for="category in NOTE_CATEGORIES"
                  :key="category.value"
                  :label="category.label"
                  :value="category.value"
                />
              </el-select>
            </el-form-item>

            <el-form-item label="Note content">
              <el-input
                v-model="noteFor(client.id).content"
                type="textarea"
                :rows="8"
                placeholder="What was discussed specifically for this client?"
                style="--ep-input-bg-color: var(--ep-color-warning-light-9)"
              />
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>
    </el-row>
  </template>

  <!-- Summary and actions -->
  <el-card v-if="selectedClients.length" shadow="never" header="What will be saved" class="mb-8">
    <p class="mb-3">
      This will create <strong>{{ selectedClients.length }}</strong> separate case note{{ selectedClients.length === 1 ? '' : 's' }}:
    </p>
    <el-descriptions :column="1" border>
      <el-descriptions-item
        v-for="item in payloadPreview"
        :key="item.client_id"
        :label="MOCK_CLIENTS.find(c => c.id === item.client_id)?.display_name"
      >
        <div class="truncate">
          {{ item.content || '(no content yet)' }}
        </div>
      </el-descriptions-item>
    </el-descriptions>

    <div class="mt-4 flex justify-end gap-2">
      <el-button @click="router.push('/')">
        Cancel
      </el-button>
      <el-button type="primary" :loading="saving" @click="saveAll">
        Save all notes
      </el-button>
    </div>
  </el-card>

  <!-- Quick create client dialog -->
  <el-dialog v-model="showCreateClient" title="Create new client" width="420">
    <el-form label-position="top" @submit.prevent="createClient">
      <el-form-item label="Display name / alias" required>
        <el-input v-model="newClientName" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="showCreateClient = false">
        Cancel
      </el-button>
      <el-button type="primary" :disabled="!newClientName.trim()" @click="createClient">
        Create
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.truncate {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
