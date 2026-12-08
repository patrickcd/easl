<script setup lang="ts">
import type { ContractOut } from '~/client'
import { easlwebApiContractsListContracts } from '~/client'
import { useDetail } from '~/composables/useDetail'

const { data: contracts, loading, error } = useDetail(async () => {
  const result = await easlwebApiContractsListContracts<true>()
  return result.data
})

function contractUrl(contract: ContractOut): string {
  return `/contracts/${contract.id}`
}
</script>

<template>
  <section>
    <h1 class="mb-4 mt-0 text-3xl font-semibold">
      Contracts
    </h1>

    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <el-skeleton v-else-if="loading" :rows="6" animated />

    <el-card v-else shadow="never">
      <el-table :data="contracts ?? []" stripe empty-text="No contracts configured yet.">
        <el-table-column label="Name" min-width="240">
          <template #default="{ row }">
            <RouterLink :to="contractUrl(row as ContractOut)">
              <strong>{{ (row as ContractOut).name }}</strong>
            </RouterLink>
          </template>
        </el-table-column>
        <el-table-column label="Type" width="120">
          <template #default="{ row }">
            <el-tag v-if="(row as ContractOut).is_gla_contract" type="info" size="small">
              GLA
            </el-tag>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column label="Projects" width="100" align="right">
          <template #default="{ row }">
            {{ (row as ContractOut).project_count }}
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </section>
</template>
