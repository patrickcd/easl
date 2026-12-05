<template>
  <div class="page">
    <van-nav-bar
      :title="isEdit ? 'Edit Task' : 'New Task'"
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
        placeholder="Select project"
        :rules="[{ required: true, message: 'Select a project' }]"
        @click="showProjectPicker = true"
      />
      <van-popup v-model:show="showProjectPicker" round position="bottom">
        <van-picker
          :columns="projectColumns"
          @confirm="onProjectConfirm"
          @cancel="showProjectPicker = false"
        />
      </van-popup>

      <!-- Target -->
      <van-field
        v-model="displayTarget"
        is-link
        readonly
        label="Target"
        placeholder="Select target (optional)"
        @click="onTargetClick"
      />
      <van-action-sheet
        v-model:show="showTargetPicker"
        title="Select target"
        :actions="targetActions"
        @select="onTargetSelect"
      />

      <!-- Client search (multi-select) -->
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
          @click="showCreateClientPopup = true"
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

      <!-- Date -->
      <van-field
        v-model="displayDate"
        is-link
        readonly
        label="Date & Time"
        placeholder="Select date and time"
        :rules="[{ required: true, message: 'Select date/time' }]"
        @click="showDatePicker = true"
      />
      <van-popup v-model:show="showDatePicker" round position="bottom">
        <van-date-picker
          v-model="datePickerValue"
          title="Select Date"
          @confirm="onDateConfirm"
          @cancel="showDatePicker = false"
        />
      </van-popup>

      <!-- Task Type -->
      <van-field
        v-model="displayTaskType"
        is-link
        readonly
        label="Task Type"
        placeholder="Select task type"
        :rules="[{ required: true, message: 'Select task type' }]"
        @click="showTaskTypePicker = true"
      />
      <van-action-sheet
        v-model:show="showTaskTypePicker"
        title="Select task type"
        :actions="taskTypeActions"
        @select="onTaskTypeSelect"
      />

      <!-- Interaction Type -->
      <van-field
        v-model="displayInteractionType"
        is-link
        readonly
        label="Interaction"
        placeholder="Select interaction type"
        :rules="[{ required: true, message: 'Select interaction type' }]"
        @click="showInteractionPicker = true"
      />
      <van-action-sheet
        v-model:show="showInteractionPicker"
        title="Select interaction"
        :actions="interactionActions"
        @select="onInteractionSelect"
      />

      <!-- Sessions -->
      <van-field
        v-model="displaySession"
        is-link
        readonly
        label="Session"
        placeholder="Select session length"
        @click="showSessionPicker = true"
      />
      <van-action-sheet
        v-model:show="showSessionPicker"
        title="Select session"
        :actions="sessionActions"
        @select="onSessionSelect"
      />

      <!-- Details -->
      <van-field
        v-model="form.details"
        rows="3"
        autosize
        label="Details"
        type="textarea"
        maxlength="500"
        placeholder="Enter details..."
        show-word-limit
      />

      <!-- Chargeable -->
      <van-cell center title="Chargeable">
        <template #right-icon>
          <van-switch v-model="form.is_chargeable" />
        </template>
      </van-cell>

      <div class="actions">
        <van-button round block type="primary" native-type="submit" :loading="saving">
          {{ isEdit ? 'Update' : 'Save' }}
        </van-button>
      </div>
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
          </div>
        </van-form>
      </div>
    </van-popup>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { showToast } from 'vant';
import { useTaskStore } from '@/stores/tasks';
import { useProjectStore } from '@/stores/projects';
import { easlwebApiClientsSearchClients, easlwebApiClientsCreateClient } from '@/client/sdk.gen';
import type { TaskRecordIn, ClientRef, ClientIn } from '@/client/types.gen';

const router = useRouter();
const route = useRoute();
const taskStore = useTaskStore();
const projectStore = useProjectStore();

const isEdit = computed(() => !!route.params.id && !String(route.params.id).startsWith('draft'));
const isDraftEdit = computed(() => String(route.params.id).startsWith('draft'));

const saving = ref(false);

const form = ref<TaskRecordIn>({
  project_id: 0,
  client_ids: [],
  target_id: null,
  date: new Date().toISOString(),
  task_type: '',
  interaction_type: '',
  details: '',
  sessions_taken: null,
  is_chargeable: true,
  is_cancelled: false,
});

// Display helpers
const displayProject = ref('');
const displayTarget = ref('');
const displayDate = ref('');
const displayTaskType = ref('');
const displayInteractionType = ref('');
const displaySession = ref('');

// Visibility
const showProjectPicker = ref(false);
const showTargetPicker = ref(false);
const showDatePicker = ref(false);
const showTaskTypePicker = ref(false);
const showInteractionPicker = ref(false);
const showSessionPicker = ref(false);
const showCreateClientPopup = ref(false);
const isCreatingClient = ref(false);

// New Client Form State
const newClient = ref<ClientIn>({
  alias: '',
  first_name: '',
  last_name: '',
});

const showCreateClientPrompt = computed(() => clientQuery.value.length >= 2 && clientResults.value.length === 0);

// Date picker
const datePickerValue = ref<string[]>([
  String(new Date().getFullYear()),
  String(new Date().getMonth() + 1).padStart(2, '0'),
  String(new Date().getDate()).padStart(2, '0'),
]);

// Client multi-select
const clientQuery = ref('');
const clientResults = ref<ClientRef[]>([]);
const selectedClients = ref<ClientRef[]>([]);

// Option definitions
interface OptionItem {
  text: string;
  value: string | number;
}

const taskTypeOptions: OptionItem[] = [
  { text: 'Direct Support', value: 'DIRECT_SUPPORT' },
  { text: 'Training Delivery', value: 'TRAINING_DELIVERY' },
  { text: 'Project Setup', value: 'PROJECT_SET_UP' },
  { text: 'Clinical Supervision', value: 'CLINICAL_SUPERVISION' },
  { text: 'Pre/Post Clinic', value: 'PRE_POST_CLINIC' },
  { text: 'Group Session', value: 'GROUP_SESSION_FACILITATION' },
  { text: 'Team Meeting', value: 'PROJECT_TEAM_MEETINGS' },
  { text: 'Case Conference', value: 'CASE_CONFERENCES' },
  { text: 'Reflective Practice', value: 'REFLECTIVE' },
  { text: 'Eat Session', value: 'EAT' },
  { text: 'Governance', value: 'GOVERNANCE' },
  { text: 'Other', value: 'OTHER' },
];

const interactionOptions: OptionItem[] = [
  { text: 'Face to Face', value: 'FACE_TO_FACE' },
  { text: 'Telephone', value: 'TELEPHONE' },
  { text: 'Email', value: 'EMAIL' },
  { text: 'Video', value: 'VIDEO' },
  { text: 'Home Visit', value: 'HOME_VISIT' },
];

const sessionOptions: OptionItem[] = [
  { text: 'Half Session (15m)', value: 'HALF' },
  { text: 'Full Session (30m)', value: 'FULL' },
  { text: 'Double Session (60m)', value: 'DOUBLE' },
];

const projectColumns = computed(() =>
  projectStore.projects.map((p) => ({ text: p.name, value: p.id }))
);

const targetActions = computed(() => {
  const proj = projectStore.projects.find((p) => p.id === form.value.project_id);
  return (proj?.targets ?? []).map((t) => ({ name: t.name, value: t.id }));
});

const taskTypeActions = computed(() =>
  taskTypeOptions.map((o) => ({ name: o.text, value: o.value }))
);

const interactionActions = computed(() =>
  interactionOptions.map((o) => ({ name: o.text, value: o.value }))
);

const sessionActions = computed(() =>
  sessionOptions.map((o) => ({ name: o.text, value: o.value }))
);

function onProjectConfirm({ selectedOptions }: any) {
  const opt = selectedOptions[0] as OptionItem;
  const proj = projectStore.projects.find((p) => p.id === Number(opt.value));
  if (proj) {
    form.value.project_id = proj.id;
    displayProject.value = proj.name;
    form.value.target_id = null;
    displayTarget.value = '';
  }
  showProjectPicker.value = false;
}

function onTargetClick() {
  if (!form.value.project_id) {
    showToast('Select a project first');
    return;
  }
  showTargetPicker.value = true;
}

function onTargetSelect(action: any) {
  form.value.target_id = action.value as number;
  displayTarget.value = action.name;
  showTargetPicker.value = false;
}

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

function onDateConfirm({ selectedValues }: any) {
  const [y, m, d] = selectedValues as string[];
  const date = new Date(Number(y), Number(m) - 1, Number(d));
  form.value.date = date.toISOString();
  displayDate.value = `${d}/${m}/${y}`;
  showDatePicker.value = false;
}

function onTaskTypeSelect(action: any) {
  form.value.task_type = action.value as string;
  displayTaskType.value = action.name;
  showTaskTypePicker.value = false;
}

function onInteractionSelect(action: any) {
  form.value.interaction_type = action.value as string;
  displayInteractionType.value = action.name;
  showInteractionPicker.value = false;
}

function onSessionSelect(action: any) {
  form.value.sessions_taken = action.value as string;
  displaySession.value = action.name;
  showSessionPicker.value = false;
}

async function onSubmit() {
  saving.value = true;
  try {
    if (isEdit.value) {
      await taskStore.updateTask(Number(route.params.id), form.value);
      showToast('Task updated');
    } else if (isDraftEdit.value) {
      await taskStore.submitTask(form.value, String(route.params.id));
      showToast('Draft synced');
    } else {
      await taskStore.submitTask(form.value);
      showToast('Task saved');
    }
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

  if (isEdit.value) {
    const task = taskStore.tasks.find((t) => t.id === Number(route.params.id));
    if (task) {
      form.value = {
        project_id: task.project.id,
        client_ids: (task.clients ?? []).map((c) => c.id),
        target_id: task.target?.id ?? null,
        date: task.date,
        task_type: task.task_type,
        interaction_type: task.interaction_type,
        details: task.details,
        sessions_taken: task.sessions_taken,
        is_chargeable: task.is_chargeable,
        is_cancelled: task.is_cancelled,
      };
      displayProject.value = task.project.name;
      displayTarget.value = task.target?.name ?? '';
      displayDate.value = new Date(task.date).toLocaleDateString('en-GB');
      displayTaskType.value = taskTypeOptions.find((t) => t.value === task.task_type)?.text ?? task.task_type;
      displayInteractionType.value = interactionOptions.find((t) => t.value === task.interaction_type)?.text ?? task.interaction_type;
      if (task.sessions_taken) {
        displaySession.value = sessionOptions.find((s) => s.value === task.sessions_taken)?.text ?? '';
      }
      selectedClients.value = [...(task.clients ?? [])];
    }
  }

  if (isDraftEdit.value) {
    const draft = taskStore.drafts.find((d) => d.id === route.params.id);
    if (draft) {
      form.value = { ...draft.payload };
      const proj = projectStore.projects.find((p) => p.id === draft.payload.project_id);
      displayProject.value = proj?.name ?? '';
      displayDate.value = new Date(draft.payload.date).toLocaleDateString('en-GB');
      displayTaskType.value = taskTypeOptions.find((t) => t.value === draft.payload.task_type)?.text ?? '';
      displayInteractionType.value = interactionOptions.find((t) => t.value === draft.payload.interaction_type)?.text ?? '';
      if (draft.payload.sessions_taken) {
        displaySession.value = sessionOptions.find((s) => s.value === draft.payload.sessions_taken)?.text ?? '';
      }
    }
  }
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
