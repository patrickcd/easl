<template>
  <div class="app-shell">
    <Header />

    <main class="dashboard">
      <FilterBar />

      <KPICards />

      <div class="charts-row">
        <SessionsByContract />
        <SessionsByClinician />
        <SessionsByTaskType />
      </div>

      <div class="bottom-row">
        <DataTable />
        <SessionsByProject />
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import Header from '../components/Header.vue';
import FilterBar from '../components/FilterBar.vue';
import KPICards from '../components/KPICards.vue';
import SessionsByContract from '../components/SessionsByContract.vue';
import SessionsByClinician from '../components/SessionsByClinician.vue';
import SessionsByTaskType from '../components/SessionsByTaskType.vue';
import SessionsByProject from '../components/SessionsByProject.vue';
import DataTable from '../components/DataTable.vue';
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.dashboard {
  flex: 1;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.charts-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 1rem;
}

.bottom-row {
  display: grid;
  grid-template-columns: 42% 58%;
  gap: 1rem;
}
</style>
