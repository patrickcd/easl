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
      <!-- Client search -->
      <van-field
        v-model="clientQuery"
        label="Client"
        placeholder="Search client name..."
        :rules="[{ required: true, message: 'Select a client' }]"
        @update:model-value="onClientSearch"
      />
      <van-cell-group v-if="clientResults.length" inset>
        <van-cell
          v-for="c in clientResults"
          :key="c.id"
          :title="c.display_name"
          clickable
          @click="selectClient(c)"
        />
      </van-cell-group>
      <van-cell v-if="form.client_id" :title="selectedClientName" center>
        <template #right-icon>
          <van-icon name="cross" @click="clearClient" />
        </template>
      </van-cell>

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

      <!-- Risk level -->
      <van-field
        v-model="displayRisk"
        is-link
        readonly
        label="Risk Level"
        placeholder="Select risk level"
        :rules="[{ required: true, message: 'Select risk level' }]"
        @click="showRiskPicker = true"
      />
      <van-action-sheet
        v-model:show="showRiskPicker"
        title="Select risk level"
        :actions="riskActions"
        @select="onRiskSelect"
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
      </div>
    </van-form>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import { showToast } from 'vant';
import { useNoteStore } from '@/stores/notes';
import { useTaskStore } from '@/stores/tasks';
import { easlwebApiClientsSearchClients } from '@/client/sdk.gen';
import type { ClientOut, CaseNoteIn } from '@/client/types.gen';
import type { TaskRecordOut } from '@/client/types.gen';

const router = useRouter();
const noteStore = useNoteStore();
const taskStore = useTaskStore();

const saving = ref(false);

const form = ref<CaseNoteIn>({
  client_id: 0,
  task_record_id: null,
  category: '',
  risk_level: '',
  content: '',
});

const displayCategory = ref('');
const displayRisk = ref('');
const displayTask = ref('');
const selectedClientName = ref('');

const showCategoryPicker = ref(false);
const showRiskPicker = ref(false);
const showTaskPicker = ref(false);

const clientQuery = ref('');
const clientResults = ref<ClientOut[]>([]);

const categoryActions = [
  { name: 'Clinical / Psychiatric', value: 'CLINICAL' },
  { name: 'Housing', value: 'HOUSING' },
  { name: 'General Social Care', value: 'GENERAL' },
];

const riskActions = [
  { name: 'Low', value: 'LOW' },
  { name: 'Medium', value: 'MEDIUM' },
  { name: 'High', value: 'HIGH' },
  { name: 'Critical', value: 'CRITICAL' },
];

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

function selectClient(client: ClientOut) {
  form.value.client_id = client.id;
  selectedClientName.value = client.display_name;
  clientQuery.value = '';
  clientResults.value = [];
}

function clearClient() {
  form.value.client_id = 0;
  selectedClientName.value = '';
}

function onCategorySelect(action: any) {
  form.value.category = action.value as string;
  displayCategory.value = action.name;
  showCategoryPicker.value = false;
}

function onRiskSelect(action: any) {
  form.value.risk_level = action.value as string;
  displayRisk.value = action.name;
  showRiskPicker.value = false;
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
</style>
