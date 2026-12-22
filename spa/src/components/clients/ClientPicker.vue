<script setup lang="ts">
import type { ClientOut } from '~/client'
import { useDebounceFn } from '@vueuse/core'
import { ElMessage } from 'element-plus'
import { computed, reactive, ref, watch } from 'vue'
import { easlwebApiClientsCreateClient, easlwebApiClientsSearchClients } from '~/client'
import { extractErrorMessage } from '~/lib/api'

const props = withDefaults(defineProps<{
  /** Selected client ids (v-model). Always an array, also in single mode,
      where it holds at most one id (case notes link one client, issue #62). */
  modelValue: number[]
  /** Allow one client only (default: unlimited, as used by task records). */
  multiple?: boolean
  /** Display names for ids chosen before mount (e.g. an existing note). */
  initialClients?: Array<{ id: number, display_name: string }>
}>(), { multiple: true })

const emit = defineEmits<{
  'update:modelValue': [ids: number[]]
  /** Chosen clients with resolved display names (id -> name may come from
      initial clients, search results or quick create). */
  'named': [clients: Array<{ id: number, display_name: string }>]
}>()

const selected = computed({
  get: () => (props.multiple ? props.modelValue : props.modelValue[0] ?? null),
  set: (value: unknown) => {
    if (props.multiple) {
      emit('update:modelValue', [...(value as number[])])
    }
    else {
      // el-select single mode clears to '' rather than null.
      const id = value == null || value === '' ? null : Number(value)
      emit('update:modelValue', id == null ? [] : [id])
    }
  },
})

/** id -> display name, for options of ids that aren't in the current search. */
const names = ref<Record<number, string>>({})

const query = ref('')
const results = ref<ClientOut[]>([])
const searching = ref(false)
const searchError = ref('')

const runSearch = useDebounceFn(async (q: string) => {
  query.value = q
  const trimmed = q.trim()
  searchError.value = ''
  if (trimmed.length < 2) {
    results.value = []
    return
  }
  searching.value = true
  try {
    const { data } = await easlwebApiClientsSearchClients<true>({
      query: { q: trimmed },
    })
    results.value = data
    for (const client of data)
      names.value[client.id] = client.display_name
  }
  catch (err) {
    searchError.value = extractErrorMessage(err)
  }
  finally {
    searching.value = false
  }
}, 300)

/** Selected clients with resolved display names. */
const chosen = computed(() => props.modelValue.map(id => ({
  id,
  display_name: names.value[id] ?? `Client #${id}`,
})))

// Publish resolved names so parents can label the current selection
// (e.g. a read-only context header) without re-searching.
watch(chosen, clients => emit('named', clients.map(c => ({ ...c }))))

/** Dropdown options: current search results plus the selected clients. */
const options = computed(() => {
  const extra = results.value
    .filter(client => !props.modelValue.includes(client.id))
    .map(client => ({ id: client.id, display_name: client.display_name }))
  return [...chosen.value, ...extra]
})

// --- Quick create (mirrors the Django client_quick_create view) ------------

const showCreate = ref(false)
const creating = ref(false)
const createError = ref('')
const createForm = reactive({ alias: '', first_name: '', last_name: '' })

function openCreate() {
  const trimmed = query.value.trim()
  const parts = trimmed.split(/\s+/)
  if (parts.length === 1) {
    createForm.alias = trimmed
    createForm.first_name = ''
    createForm.last_name = ''
  }
  else if (parts.length >= 2) {
    createForm.alias = trimmed
    createForm.first_name = parts[0]
    createForm.last_name = parts.slice(1).join(' ')
  }
  else {
    createForm.alias = ''
    createForm.first_name = ''
    createForm.last_name = ''
  }
  createError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  if (!createForm.alias.trim()) {
    createError.value = 'Alias is required.'
    return
  }
  creating.value = true
  createError.value = ''
  try {
    const { data } = await easlwebApiClientsCreateClient<true>({
      body: {
        alias: createForm.alias.trim(),
        first_name: createForm.first_name.trim() || undefined,
        last_name: createForm.last_name.trim() || undefined,
      },
    })
    names.value[data.id] = data.display_name
    if (props.multiple) {
      if (!props.modelValue.includes(data.id))
        emit('update:modelValue', [...props.modelValue, data.id])
    }
    else {
      // Single mode: a quick-created client replaces the selection.
      emit('update:modelValue', [data.id])
    }
    showCreate.value = false
    ElMessage.success(`Client created: ${data.display_name}`)
  }
  catch (err) {
    createError.value = extractErrorMessage(err)
  }
  finally {
    creating.value = false
  }
}

// Seed display names synchronously (immediate watch, runs during setup)
// so the first render already labels preselected clients correctly.
// el-select in remote mode never refreshes a tag's label after its option
// has registered (setSelected is skipped for remote on label change), so
// seeding any later would leave the raw id / "Client #N" fallback visible.
// The watcher also covers props that arrive after mount (notes edit loads
// its clients async and passes them once the detail fetch resolves).
watch(
  () => props.initialClients,
  (clients) => {
    for (const client of clients ?? [])
      names.value[client.id] = client.display_name
  },
  { immediate: true },
)
</script>

<template>
  <div>
    <el-select
      v-model="selected"
      :multiple="multiple"
      filterable
      remote
      clearable
      :reserve-keyword="false"
      :remote-method="runSearch"
      :loading="searching"
      placeholder="Search by name or chain ID…"
      class="client-picker"
    >
      <el-option
        v-for="option in options"
        :key="option.id"
        :label="option.display_name"
        :value="option.id"
      />
      <template #empty>
        <el-text v-if="query.trim().length < 2" type="info" size="small">
          Type at least 2 characters…
        </el-text>
      </template>
      <template v-if="query.trim().length >= 2 && !results.length && !searching && !searchError" #footer>
        <el-button link type="primary" @click="openCreate">
          Create '{{ query.trim() }}'?
        </el-button>
      </template>
    </el-select>
    <el-text v-if="searchError" type="danger" size="small">
      {{ searchError }}
    </el-text>

    <el-dialog v-model="showCreate" title="Create Client" width="420">
      <el-form label-position="top" @submit.prevent="submitCreate">
        <el-form-item label="Street Name / Alias" required>
          <el-input v-model="createForm.alias" />
        </el-form-item>
        <el-form-item label="First Name">
          <el-input v-model="createForm.first_name" />
        </el-form-item>
        <el-form-item label="Last Name">
          <el-input v-model="createForm.last_name" />
        </el-form-item>
        <el-text v-if="createError" type="danger" size="small">
          {{ createError }}
        </el-text>
      </el-form>
      <template #footer>
        <el-button @click="showCreate = false">
          Cancel
        </el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">
          Create
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.client-picker {
  width: 300px;
}
</style>
