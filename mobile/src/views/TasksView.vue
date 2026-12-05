<template>
  <div class="page">
    <van-pull-refresh v-model="refreshing" @refresh="onRefresh">
      <van-list
        v-model:loading="taskStore.loading"
        :finished="true"
        finished-text=""
      >
        <van-cell-group inset>
          <van-cell
            v-for="task in taskStore.allItems"
            :key="String(task.id)"
            :title="taskTypeLabel(String(task.task_type))"
            :label="formatDate(String(task.date)) + (task.clients?.length ? ' · ' + task.clients.map((c: any) => c.display_name).join(', ') : '')"
            clickable
            @click="onTaskClick(task)"
          >
            <template #right-icon>
              <van-tag v-if="task.isDraft" type="warning">Draft</van-tag>
              <van-tag v-else-if="task.is_chargeable" type="primary">Chargeable</van-tag>
              <van-tag v-else type="default">Non-charge</van-tag>
            </template>
          </van-cell>
        </van-cell-group>

        <van-empty v-if="!taskStore.loading && taskStore.allItems.length === 0" description="No tasks yet" />
      </van-list>
    </van-pull-refresh>

    <van-floating-bubble
      v-model:offset="fabOffset"
      axis="xy"
      icon="plus"
      @click="router.push({ name: 'task-new' })"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import { useTaskStore } from '@/stores/tasks';

const router = useRouter();
const taskStore = useTaskStore();
const refreshing = ref(false);
const fabOffset = ref({ x: window.innerWidth - 64, y: window.innerHeight - 120 });

function onRefresh() {
  taskStore.fetchTasks().finally(() => {
    refreshing.value = false;
  });
}

function onTaskClick(task: Record<string, any>) {
  router.push({ name: 'task-edit', params: { id: task.id } });
}

function formatDate(iso: string) {
  const d = new Date(iso);
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
}

function taskTypeLabel(type: string) {
  const map: Record<string, string> = {
    DIRECT_SUPPORT: 'Direct Support',
    TRAINING_DELIVERY: 'Training',
    PROJECT_SET_UP: 'Project Setup',
    CLINICAL_SUPERVISION: 'Clinical Supervision',
    PRE_POST_CLINIC: 'Pre/Post Clinic',
    GROUP_SESSION_FACILITATION: 'Group Session',
    PROJECT_TEAM_MEETINGS: 'Team Meeting',
    CASE_CONFERENCES: 'Case Conference',
    REFLECTIVE: 'Reflective Practice',
    EAT: 'Eat Session',
    GOVERNANCE: 'Governance',
    OTHER: 'Other',
  };
  return map[type] || type;
}

onMounted(() => {
  taskStore.fetchTasks();
  taskStore.retryDrafts().catch(() => {});
});
</script>

<style scoped>
.page {
  padding-bottom: 1rem;
}
</style>
