<template>
  <div class="app-frame">
    <div class="app">
      <van-nav-bar
        v-if="showNavBar"
        title="EASL Field App"
        fixed
        placeholder
      />
      <main class="main">
        <router-view />
      </main>
      <van-tabbar v-model="activeTab">
        <van-tabbar-item icon="wap-home-o" @click="goHome">Home</van-tabbar-item>
        <van-tabbar-item icon="apps-o" :to="{ name: 'home' }">App</van-tabbar-item>
        <van-tabbar-item icon="records-o" :to="{ name: 'tasks' }">Tasks</van-tabbar-item>
        <van-tabbar-item icon="notes-o" :to="{ name: 'notes' }">Notes</van-tabbar-item>
      </van-tabbar>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useRoute } from 'vue-router';

const route = useRoute();

const showNavBar = computed(() => {
  const names = ['home', 'tasks', 'notes'];
  return names.includes(String(route.name));
});

// Map route names to tab indices (0=Home external, 1=App, 2=Tasks, 3=Notes)
const activeTab = computed(() => {
  const map: Record<string, number> = { home: 1, tasks: 2, notes: 3 };
  return map[String(route.name)] ?? 1;
});

function goHome() {
  window.location.href = '/';
}
</script>

<style scoped>
.app-frame {
  min-height: 100vh;
  background: #e5e5e5;
}
.app {
  min-height: 100vh;
  background: #f7f8fa;
  position: relative;
}
.main {
  padding: 0.75rem;
  padding-bottom: calc(50px + 1rem);
}

/* Desktop: centre the app like a tablet */
@media (min-width: 720px) {
  .app {
    max-width: 720px;
    margin: 0 auto;
    box-shadow: 0 0 16px rgba(0, 0, 0, 0.08);
  }

  /* Pin Vant fixed components to the centred frame */
  :deep(.van-nav-bar--fixed) {
    left: 50% !important;
    right: auto !important;
    transform: translateX(-50%) !important;
    max-width: 720px !important;
    width: 100% !important;
  }

  :deep(.van-tabbar--fixed) {
    left: 50% !important;
    right: auto !important;
    transform: translateX(-50%) !important;
    max-width: 720px !important;
    width: 100% !important;
  }
}
</style>
