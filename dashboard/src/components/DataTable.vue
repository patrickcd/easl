<template>
  <div class="table-container">
    <table class="data-table">
      <thead>
        <tr>
          <th class="col-contract">Contract</th>
          <th class="col-target-qtr">Target Sessions per Qtr</th>
          <th class="col-target-date">Target Sessions to Date</th>
          <th class="col-sessions">Sessions Delivered</th>
        </tr>
      </thead>
      <tbody>
        <template
          v-for="(row, idx) in dataStore.contractTableData"
          :key="row.name"
        >
          <tr
            :class="{ expanded: row.expanded }"
          >
            <td class="col-contract">
              <button
                @click="dataStore.toggleRow(idx)"
                class="expand-btn"
                :aria-expanded="row.expanded"
              >
                {{ row.expanded ? '[-]' : '[+]' }}
              </button>
              {{ row.name }}
            </td>
            <td class="col-target-qtr">
              {{ row.targetPerQtr !== null ? formatNumber(row.targetPerQtr, 2) : '' }}
            </td>
            <td class="col-target-date">
              {{ row.targetToDate !== null ? row.targetToDate : '' }}
            </td>
            <td class="col-sessions">
              {{ row.sessionsDelivered !== null ? formatNumber(row.sessionsDelivered, 2) : '' }}
            </td>
          </tr>
          <!-- Child project rows -->
          <tr
            v-if="row.expanded && row._projects"
            class="child-rows"
          >
            <td :colspan="4" class="child-projects">
              <table class="child-table">
                <thead>
                  <tr>
                    <th>Project</th>
                    <th>Target per Qtr</th>
                    <th>Target to Date</th>
                    <th>Sessions Delivered</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="proj in row._projects" :key="proj.name">
                    <td>{{ proj.name }}</td>
                    <td class="text-right">{{ proj.target_per_quarter ? formatNumber(proj.target_per_quarter, 2) : '' }}</td>
                    <td class="text-right">{{ proj.target_to_date }}</td>
                    <td class="text-right">{{ proj.sessions_delivered ? formatNumber(proj.sessions_delivered, 2) : '' }}</td>
                  </tr>
                </tbody>
              </table>
            </td>
          </tr>
        </template>
      </tbody>
      <tfoot>
        <tr class="total-row">
          <td><strong>Total</strong></td>
          <td class="col-target-qtr">
            <strong>{{ formatNumber(totals.targetPerQtr, 2) }}</strong>
          </td>
          <td class="col-target-date">
            <strong>{{ totals.targetToDate }}</strong>
          </td>
          <td class="col-sessions">
            <strong>{{ formatNumber(totals.sessionsDelivered, 2) }}</strong>
          </td>
        </tr>
      </tfoot>
    </table>
  </div>
</template>

<script setup lang="ts">
import { useDashboardDataStore } from '../stores/data';

const dataStore = useDashboardDataStore();
const totals = dataStore.totals;

function formatNumber(value: number, decimals: number): string {
  return value.toLocaleString('en-GB', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}
</script>

<style scoped>
.table-container {
  border: 1px solid #81D4FA;
  border-radius: 6px;
  background: white;
  overflow: auto;
  max-height: 400px;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}

.data-table thead {
  position: sticky;
  top: 0;
  z-index: 1;
}

.data-table th {
  background: #f8f9fa;
  border-bottom: 2px solid #2c3e50;
  font-weight: 700;
  color: #333;
  padding: 0.6rem 0.75rem;
  text-align: left;
}

.data-table td {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid #e8e8e8;
}

.data-table tbody tr:nth-child(even) {
  background: #fafafa;
}

.data-table tbody tr:hover {
  background: #f0f7fc;
}

.col-contract {
  width: 40%;
}

.col-target-qtr,
.col-target-date,
.col-sessions {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.expand-btn {
  border: none;
  background: none;
  cursor: pointer;
  font-family: monospace;
  font-weight: 700;
  color: #22A7F0;
  margin-right: 0.5rem;
  padding: 0;
  font-size: 0.8rem;
}

.expand-btn:hover {
  color: #0d6efd;
}

.tfoot {
  position: sticky;
  bottom: 0;
  background: white;
  z-index: 1;
}

.total-row td {
  border-top: 2px solid #2c3e50;
  padding-top: 0.75rem;
  padding-bottom: 0.75rem;
}

.child-rows td {
  padding: 0;
  border-bottom: none;
  background: #f0f7fc;
}

.child-projects {
  padding: 0.5rem 1rem 0.5rem 2.5rem;
}

.child-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.8rem;
}

.child-table th {
  background: #f0f7fc;
  font-weight: 600;
  color: #555;
  padding: 0.3rem 0.75rem;
  text-align: left;
  font-size: 0.7rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.child-table td {
  padding: 0.25rem 0.75rem;
  border-bottom: 1px solid #e8e8e8;
}

.text-right {
  text-align: right;
}
</style>
