<template>
  <van-cell-group inset title="Quick Actions">
    <van-cell title="Create Task Record" is-link :to="{ name: 'task-new' }" />
    <van-cell title="Create Case Note" is-link :to="{ name: 'note-new' }" />
    <van-cell title="My Recent Tasks" is-link :to="{ name: 'tasks' }" />
  </van-cell-group>

  <van-cell-group inset title="Status">
    <van-cell title="Connection">
      <template #value>
        <van-tag :type="online ? 'success' : 'warning'">
          {{ online ? 'Online' : 'Offline' }}
        </van-tag>
      </template>
    </van-cell>
    <van-cell title="Drafts">
      <template #value>
        <van-tag :type="draftCount > 0 ? 'warning' : 'success'">
          {{ draftCount }} pending
        </van-tag>
      </template>
    </van-cell>
  </van-cell-group>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from 'vue';
import { useTaskStore } from '@/stores/tasks';

const taskStore = useTaskStore();
const online = ref(navigator.onLine);
const draftCount = computed(() => taskStore.drafts.filter((d) => !d.synced).length);

function updateStatus() {
  online.value = navigator.onLine;
}

onMounted(() => {
  window.addEventListener('online', updateStatus);
  window.addEventListener('offline', updateStatus);
});

onUnmounted(() => {
  window.removeEventListener('online', updateStatus);
  window.removeEventListener('offline', updateStatus);
});
</script>
