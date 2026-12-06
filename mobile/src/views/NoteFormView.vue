<template>
  <div class="page">
    <van-nav-bar
      title="Quick Note"
      left-text="Back"
      left-arrow
      @click-left="router.back()"
      fixed
      placeholder
    />

    <van-form @submit="onSubmit" class="form">
      <!-- Project -->
      <van-field
        v-model="displayProject"
        is-link
        readonly
        label="Project"
        placeholder="Select project (optional)"
        @click="showProjectPicker = true"
      />
      <van-popup v-model:show="showProjectPicker" round position="bottom">
        <van-picker
          :columns="projectColumns"
          @confirm="onProjectConfirm"
          @cancel="showProjectPicker = false"
        />
      </van-popup>

      <!-- Client multi-select -->
      <van-field
        v-model="clientQuery"
        label="Clients"
        placeholder="Search and add clients..."
        @update:model-value="onClientSearch"
      />
      <van-cell-group v-if="clientResults.length || showCreateClientPrompt" inset>
        <van-cell
          v-for="c in clientResults"
          :key="c.id"
          :title="c.display_name"
          clickable
          @click="addClient(c)"
        />
        <van-cell
          v-if="showCreateClientPrompt"
          title="No clients found. Create new?"
          is-link
          @click="onOpenCreateClientPopup"
        />
      </van-cell-group>
      <van-cell-group v-if="selectedClients.length" inset class="selected-clients">
        <van-cell
          v-for="c in selectedClients"
          :key="c.id"
          :title="c.display_name"
          center
          class="client-pill"
        >
          <template #right-icon>
            <van-icon name="cross" @click="removeClient(c.id)" />
          </template>
        </van-cell>
      </van-cell-group>

      <!-- Category -->
      <van-field
        v-model="displayCategory"
        is-link
        readonly
        label="Category"
        placeholder="Select category"
        :rules="[{ required: true, message: 'Select a category' }]"
        @click="showCategoryPicker = true"
      />
      <van-action-sheet
        v-model:show="showCategoryPicker"
        title="Select category"
        :actions="categoryActions"
        @select="onCategorySelect"
      />

      <!-- Content -->
      <van-field
        v-model="form.content"
        rows="6"
        autosize
        label="Note"
        type="textarea"
        maxlength="2000"
        placeholder="Enter note details..."
        show-word-limit
        :rules="[{ required: true, message: 'Enter note content' }]"
      />

      <!-- Linked task -->
      <van-field
        v-if="recentTasks.length"
        v-model="displayTask"
        is-link
        readonly
        label="Link to Task"
        placeholder="Optional — link a recent task"
        @click="showTaskPicker = true"
      />
      <van-action-sheet
        v-model:show="showTaskPicker"
        title="Link to recent task"
        :actions="taskActions"
        @select="onTaskSelect"
      />

      <van-notice-bar color="#1989fa" background="#ecf9ff" left-icon="info-o">
        For documents / full editor use the web app on your laptop.
      </van-notice-bar>

      <div class="actions">
        <van-button round block type="primary" native-type="submit" :loading="saving">
          Save Note
        </van-button>
      </div >
    </van-form>

    <!-- Create New Client Popup -->
    <van-popup v-model:show="showCreateClientPopup" round position="bottom" :style="{ height: 'auto' }">
      <div style="padding: 16px;">
        <h3 style="margin-top: 0;">New Client</h3>
        <van-form @submit="onSubmitNewClient">
          <van-field v-model="newClient.alias" label="Alias" required placeholder="e.g. Street name" />
          <van-field v-model="newClient.first_name" label="First Name" />
          <van-field v-model="newClient.last_name" label="Last Name" />
          <div class="actions" style="margin-top: 20px;">
            <van-button block type="primary" native-type="submit" :loading="isCreatingClient">Create</van-button>
            <van-button block plain @click="showCreateClientPopup = false" style="margin-top: 8px;">Cancel</van-button>
          </div >
        </van-form>
      </div>
    </van-popup>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import { showToast } from 'vant';
import { useNoteStore } from '@/stores/notes';
import { useTaskStore } from '@/stores/tasks';
import { useProjectStore } from '@/stores/projects';
import { easlwebApiClientsSearchClients, easlwebApiClientsCreateClient } from '@/client/sdk.gen';
import type { CaseNoteIn, ClientRef, ClientIn } from '@/client/types.gen';
import type { TaskRecordOut } from '@/client/types.gen';

const router = useRouter();
const noteStore = useNoteStore();
const taskStore = useTaskStore();
const projectStore = useProjectStore();

const saving = ref(false);

const form = ref<CaseNoteIn>({
  project_id: null,
  client_ids: [],
  task_record_id: null,
  category: '',
  content: '',
});

const displayProject = ref('');
const displayCategory = ref('');
const displayTask = ref('');

const showProjectPicker = ref(false);
const showCategoryPicker = ref(false);
const showTaskPicker = ref(false);

const clientQuery = ref('');
const clientResults = ref<ClientRef[]>([]);
const selectedClients = ref<ClientRef[]>([]);

const showCreateClientPopup = ref(false);
const isCreatingClient = ref(false);

// New Client Form State
const newClient = ref<ClientIn & { first_name: string; last_name: string }>({
  alias: '',
  first_name: '',
  last_name: '',
});

const showCreateClientPrompt = computed(() => clientQuery.value.length >= 2 && clientResults.value.length === 0);

const categoryActions = [
  { name: 'Clinical / Psychiatric', value: 'CLINICAL' },
  { name: 'Housing', value: 'HOUSING' },
  { name: 'General Social Care', value: 'GENERAL' },
];



const projectColumns = computed(() =>
  [{ text: 'No project', value: 0 }, ...projectStore.projects.map((p) => ({ text: p.name, value: p.id }))]
);

const recentTasks = computed(() => taskStore.tasks.slice(0, 10));
const taskActions = computed(() =>
  recentTasks.value.map((t: TaskRecordOut) => ({
    name: `${t.project.name} · ${new Date(t.date).toLocaleDateString('en-GB')}`,
    value: t.id,
  }))
);

async function onClientSearch(val: string) {
  if (!val || val.length < 2) {
    clientResults.value = [];
    return;
  }
  try {
    const { data } = await easlwebApiClientsSearchClients({ query: { q: val } });
    clientResults.value = data ?? [];
  } catch {
    clientResults.value = [];
  }
}

async function onSubmitNewClient() {
  isCreatingClient.value = true;
  try {
    const { data } = await easlwebApiClientsCreateClient({ body: newClient.value });
    if (data) {
      addClient(data);
      showToast('Client created');
      showCreateClientPopup.value = false;
      // Reset form
      newClient.value = { alias: '', first_name: '', last_name: '' };
    }
  } catch (e: any) {
    showToast(e.message || 'Failed to create client');
  } finally {
    isCreatingClient.value = false;
  }
}

function onOpenCreateClientPopup() {
  const query = clientQuery.value.trim();
  const parts = query.split(/\s+/);

  let alias = '';
  let firstName = '';
  let lastName = '';

  if (parts.length === 1 && parts[0] !== '') {
    alias = parts[0];
  } else if (parts.length >= 2) {
    firstName = parts[0];
    lastName = parts.slice(1).join(' ');
    alias = query; // Use full query as alias to satisfy required field
  }

  newClient.value = {
    alias,
    first_name: firstName,
    last_name: lastName,
  };

  showCreateClientPopup.value = true;
}

function addClient(client: ClientRef) {
  if (!selectedClients.value.find((c) => c.id === client.id)) {
    selectedClients.value.push(client);
    form.value.client_ids = selectedClients.value.map((c) => c.id);
  }
  clientQuery.value = '';
  clientResults.value = [];
}

function removeClient(id: number) {
  selectedClients.value = selectedClients.value.filter((c) => c.id !== id);
  form.value.client_ids = selectedClients.value.map((c) => c.id);
}

function onProjectConfirm({ selectedOptions }: any) {
  const opt = selectedOptions[0];
  const id = Number(opt.value);
  form.value.project_id = id || null;
  displayProject.value = opt.text;
  showProjectPicker.value = false;
}

function onCategorySelect(action: any) {
  form.value.category = action.value as string;
  displayCategory.value = action.name;
  showCategoryPicker.value = false;
}

function onTaskSelect(action: any) {
  form.value.task_record_id = action.value as number;
  displayTask.value = action.name;
  showTaskPicker.value = false;
}

async function onSubmit() {
  saving.value = true;
  try {
    await noteStore.submitNote(form.value);
    showToast('Note saved');
    router.back();
  } catch (e: any) {
    showToast(e.message || 'Saved offline as draft');
    router.back();
  } finally {
    saving.value = false;
  }
}

onMounted(() => {
  projectStore.fetchProjects();
  taskStore.fetchTasks();
});
</script>

<style scoped>
.page {
  padding-bottom: 2rem;
}
.form {
  padding: 0 0.5rem;
}
.actions {
  margin-top: 1.5rem;
  padding: 0 1rem;
}
.selected-clients {
  margin-top: 0.5rem;
}
.selected-clients .client-pill {
  background: #e8f4fd;
  border: 1px solid #b3d8f7;
  border-radius: 999px;
  margin-bottom: 0.35rem;
}
.selected-clients .client-pill:last-child {
  margin-bottom: 0;
}
</style>
