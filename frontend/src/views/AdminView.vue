<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError, api } from '../api/client'
import type {
  AdminUser,
  DataSourceDetail,
  Household,
  ImportHistoryItem,
  ImportResponse,
  Role
} from '../api/types'
import AppIcon from '../components/AppIcon.vue'
import SpotlightCard from '../components/SpotlightCard.vue'
import { currentLocaleTag, t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { formatDataSourceName, formatNumber, formatPeople } from '../utils/format'

const store = useEnergyStore()
const state = store.state
const router = useRouter()

const users = ref<AdminUser[]>([])
const households = ref<Household[]>([])
const imports = ref<ImportHistoryItem[]>([])
const importTotal = ref(0)
const loading = ref(false)
const pageError = ref('')
const userQuery = ref('')

const showCreateUser = ref(false)
const createBusy = ref(false)
const createError = ref('')
const createForm = reactive<{
  username: string
  password: string
  display_name: string
  role: Role
}>({
  username: '',
  password: '',
  display_name: '',
  role: 'user'
})

const assignUser = ref<AdminUser | null>(null)
const assignSearch = ref('')
const assignIds = ref<number[]>([])
const assignBusy = ref(false)
const assignError = ref('')

const importFile = ref<File | null>(null)
const importDryRun = ref(true)
const importName = ref('')
const importBusy = ref(false)
const importResult = ref<ImportResponse | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const dataSources = ref<DataSourceDetail[]>([])
const confirmSourceId = ref<string | null>(null)
const deletingSourceId = ref<string | null>(null)

const isAdmin = computed(() => state.user?.role === 'admin')
const filteredUsers = computed(() => {
  const query = userQuery.value.trim().toLowerCase()
  if (!query) return users.value
  return users.value.filter(
    (user) =>
      user.username.toLowerCase().includes(query) ||
      (user.display_name || '').toLowerCase().includes(query)
  )
})
const activeUsers = computed(() => users.value.filter((user) => user.is_active).length)
const assignedHouseholds = computed(
  () => households.value.filter((home) => home.owner_user_id != null).length
)
const unassignedHouseholds = computed(
  () => households.value.length - assignedHouseholds.value
)
const visibleAssignHouseholds = computed(() => {
  const query = assignSearch.value.trim().toLowerCase()
  const matching = households.value.filter((home) => {
    if (!query) return true
    return (
      home.display_name.toLowerCase().includes(query) ||
      String(home.household_id).includes(query)
    )
  })
  const selected = matching.filter((home) => assignIds.value.includes(home.household_id))
  const unselected = matching.filter(
    (home) => !assignIds.value.includes(home.household_id)
  )
  return [...selected, ...unselected].slice(0, 80)
})
const assignHiddenCount = computed(() => {
  const query = assignSearch.value.trim().toLowerCase()
  const matched = households.value.filter((home) => {
    if (!query) return true
    return (
      home.display_name.toLowerCase().includes(query) ||
      String(home.household_id).includes(query)
    )
  })
  return Math.max(0, matched.length - visibleAssignHouseholds.value.length)
})

function readableError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'USERNAME_EXISTS') return t('admin.error.usernameExists')
    if (error.code === 'FORBIDDEN_ADMIN') return t('admin.error.forbiddenAdmin')
    return error.message
  }
  return error instanceof Error ? error.message : t('admin.error.operationFailed')
}

function handleAuthError(error: unknown): boolean {
  if (error instanceof ApiError && error.status === 401) {
    store.disconnectApi()
    return true
  }
  if (error instanceof ApiError && error.code === 'FORBIDDEN_ADMIN') {
    void router.replace('/overview')
    return true
  }
  return false
}

async function loadAdminData(): Promise<void> {
  loading.value = true
  pageError.value = ''
  try {
    const [userItems, householdItems, importPage, sourceItems] = await Promise.all([
      api.allAdminUsers(),
      api.allAdminHouseholds(),
      api.imports(1, 20),
      api.adminDataSources()
    ])
    users.value = userItems
    households.value = householdItems
    imports.value = importPage.items
    importTotal.value = importPage.total
    dataSources.value = sourceItems
  } catch (error) {
    if (!handleAuthError(error)) pageError.value = readableError(error)
  } finally {
    loading.value = false
  }
}

function resetCreateForm(): void {
  createForm.username = ''
  createForm.password = ''
  createForm.display_name = ''
  createForm.role = 'user'
  createError.value = ''
}

function openCreateUser(): void {
  resetCreateForm()
  showCreateUser.value = true
}

async function submitCreateUser(): Promise<void> {
  createBusy.value = true
  createError.value = ''
  try {
    const created = await api.createAdminUser({
      username: createForm.username.trim(),
      password: createForm.password,
      display_name: createForm.display_name.trim() || null,
      role: createForm.role
    })
    users.value = [...users.value, created].sort((a, b) => a.id - b.id)
    showCreateUser.value = false
    store.notify(t('admin.toast.createdUser', { name: created.username }))
  } catch (error) {
    if (!handleAuthError(error)) createError.value = readableError(error)
  } finally {
    createBusy.value = false
  }
}

async function updateUser(
  user: AdminUser,
  payload: { role?: Role; is_active?: boolean }
): Promise<void> {
  if (user.id === state.user?.id && payload.is_active === false) {
    store.notify(t('admin.toast.cannotDeactivateSelf'), 'warn')
    return
  }
  try {
    const updated = await api.updateAdminUser(user.id, payload)
    const index = users.value.findIndex((item) => item.id === updated.id)
    if (index >= 0) users.value[index] = updated
    store.notify(t('admin.toast.updatedUser', { name: updated.username }))
  } catch (error) {
    if (!handleAuthError(error)) store.notify(readableError(error), 'warn')
  }
}

function onRoleChange(user: AdminUser, event: Event): void {
  const role = (event.target as HTMLSelectElement).value as Role
  if (role === user.role) return
  if (user.id === state.user?.id) {
    store.notify(t('admin.toast.cannotChangeOwnRole'), 'warn')
    return
  }
  void updateUser(user, { role })
}

function openAssignment(user: AdminUser): void {
  assignUser.value = user
  assignSearch.value = ''
  assignError.value = ''
  assignIds.value = households.value
    .filter((home) => home.owner_user_id === user.id)
    .map((home) => home.household_id)
}

function toggleAssignHousehold(id: number): void {
  const index = assignIds.value.indexOf(id)
  if (index >= 0) assignIds.value.splice(index, 1)
  else assignIds.value.push(id)
}

async function saveAssignment(): Promise<void> {
  if (!assignUser.value) return
  if (!assignIds.value.length) {
    assignError.value = t('admin.errorAssignAtLeastOne')
    return
  }
  assignBusy.value = true
  assignError.value = ''
  try {
    await api.assignAdminHouseholds(assignUser.value.id, assignIds.value)
    const username = assignUser.value.username
    assignUser.value = null
    await loadAdminData()
    await store.refreshData()
    store.notify(t('admin.toast.updatedAssignment', { name: username }))
  } catch (error) {
    if (!handleAuthError(error)) assignError.value = readableError(error)
  } finally {
    assignBusy.value = false
  }
}

function pickImportFile(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] || null
  importFile.value = file
  importResult.value = null
  if (file && !importName.value.trim()) {
    importName.value = file.name.replace(/\.csv$/i, '')
  }
}

async function runImport(): Promise<void> {
  if (!importFile.value) return
  importBusy.value = true
  importResult.value = null
  try {
    const result = await api.uploadImport(
      importFile.value,
      importDryRun.value,
      importDryRun.value ? undefined : importName.value.trim() || undefined
    )
    importResult.value = result
    if (result.status === 'completed') {
      const [sourceItems, importPage] = await Promise.all([
        api.adminDataSources(),
        api.imports(1, 20)
      ])
      dataSources.value = sourceItems
      imports.value = importPage.items
      importTotal.value = importPage.total
      await store.loadDataSources()
      store.notify(
        t('admin.toast.sourceCreated', { name: result.data_source_name ?? '' })
      )
    } else {
      store.notify(t('admin.toast.csvValidated'))
    }
  } catch (error) {
    if (!handleAuthError(error)) store.notify(readableError(error), 'warn')
  } finally {
    importBusy.value = false
  }
}

async function removeDataSource(source: DataSourceDetail): Promise<void> {
  if (confirmSourceId.value !== source.id) {
    confirmSourceId.value = source.id
    return
  }
  confirmSourceId.value = null
  deletingSourceId.value = source.id
  try {
    await api.deleteDataSource(source.id)
    dataSources.value = await api.adminDataSources()
    await store.loadDataSources()
    store.notify(t('admin.toast.sourceDeleted', { name: source.name }))
  } catch (error) {
    if (!handleAuthError(error)) store.notify(readableError(error), 'warn')
  } finally {
    deletingSourceId.value = null
  }
}

function formatImportedAt(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString(currentLocaleTag(), {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

onMounted(() => {
  if (!isAdmin.value) {
    void router.replace('/overview')
    return
  }
  void loadAdminData()
})
</script>

<template>
  <div class="admin-view">
    <section class="admin-stats" :aria-label="t('admin.overviewAria')">
      <SpotlightCard class="admin-stat" role="article" spotlight-color="#0a84ff">
        <span class="admin-stat-icon blue"><AppIcon name="shield" :size="15" /></span>
        <span><small>{{ t('admin.systemUsers') }}</small><strong>{{ formatNumber(users.length) }}</strong></span>
        <em>{{ t('admin.activeCount', { count: activeUsers }) }}</em>
      </SpotlightCard>
      <SpotlightCard class="admin-stat" role="article" spotlight-color="#22c55e">
        <span class="admin-stat-icon green"><AppIcon name="home" :size="15" /></span>
        <span><small>{{ t('admin.allHomes') }}</small><strong>{{ formatNumber(households.length) }}</strong></span>
        <em>{{ t('admin.assignedCount', { count: assignedHouseholds }) }}</em>
      </SpotlightCard>
      <SpotlightCard class="admin-stat" role="article" spotlight-color="#ff9f0a">
        <span class="admin-stat-icon orange"><AppIcon name="database" :size="15" /></span>
        <span><small>{{ t('admin.unassignedHomes') }}</small><strong>{{ formatNumber(unassignedHouseholds) }}</strong></span>
        <em>{{ t('admin.unassignedHint') }}</em>
      </SpotlightCard>
      <SpotlightCard class="admin-stat" role="article" spotlight-color="#8b5cf6">
        <span class="admin-stat-icon violet"><AppIcon name="refresh" :size="15" /></span>
        <span><small>{{ t('admin.importBatches') }}</small><strong>{{ formatNumber(importTotal) }}</strong></span>
        <em>{{ t('admin.importHint') }}</em>
      </SpotlightCard>
    </section>

    <div v-if="pageError" class="admin-page-error">
      <AppIcon name="alert" :size="15" />
      <span>{{ pageError }}</span>
      <button type="button" @click="loadAdminData">{{ t('common.retry') }}</button>
    </div>

    <div class="admin-grid">
      <SpotlightCard
        class="card admin-users-card"
        role="region"
        spotlight-color="#0a84ff"
      >
        <div class="admin-card-head">
          <div>
            <h2>{{ t('admin.usersTitle') }}</h2>
            <p>{{ t('admin.usersDesc') }}</p>
          </div>
          <div class="admin-card-actions">
            <label class="admin-search">
              <AppIcon name="search" :size="12" />
              <input v-model.trim="userQuery" type="search" :placeholder="t('admin.searchUsername')">
            </label>
            <button class="admin-primary" type="button" @click="openCreateUser">
              <AppIcon name="plus" :size="12" />
              {{ t('admin.newUser') }}
            </button>
          </div>
        </div>

        <div v-if="loading" class="admin-loading">
          <span class="spinner"></span>
          {{ t('admin.loadingData') }}
        </div>

        <div v-else class="table-scroll">
          <table class="admin-table">
            <thead>
              <tr>
                <th>{{ t('admin.user') }}</th>
                <th>{{ t('admin.role') }}</th>
                <th>{{ t('admin.homes') }}</th>
                <th>{{ t('admin.status') }}</th>
                <th class="admin-table-actions">{{ t('admin.actions') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="user in filteredUsers" :key="user.id">
                <td>
                  <span class="admin-user-cell">
                    <span class="admin-avatar">{{ user.username.slice(0, 1).toUpperCase() }}</span>
                    <span>
                      <strong>{{ user.display_name || user.username }}</strong>
                      <small>@{{ user.username }} · ID {{ user.id }}</small>
                    </span>
                  </span>
                </td>
                <td>
                  <select
                    class="admin-role-select"
                    :value="user.role"
                    :disabled="user.id === state.user?.id"
                    @change="onRoleChange(user, $event)"
                  >
                    <option value="user">{{ t('admin.roleUser') }}</option>
                    <option value="admin">{{ t('admin.roleAdmin') }}</option>
                  </select>
                </td>
                <td>{{ t('units.homes', { count: user.household_count }) }}</td>
                <td>
                  <span class="admin-status" :class="{ inactive: !user.is_active }">
                    <i></i>{{ user.is_active ? t('admin.statusActive') : t('admin.statusInactive') }}
                  </span>
                </td>
                <td>
                  <span class="admin-row-actions">
                    <button type="button" @click="openAssignment(user)">
                      {{ t('admin.assignHome') }}
                    </button>
                    <button
                      type="button"
                      :disabled="user.id === state.user?.id"
                      @click="updateUser(user, { is_active: !user.is_active })"
                    >
                      {{ user.is_active ? t('admin.deactivate') : t('admin.activate') }}
                    </button>
                  </span>
                </td>
              </tr>
              <tr v-if="!filteredUsers.length">
                <td colspan="5" class="admin-empty">{{ t('admin.noMatchingUsers') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </SpotlightCard>

      <aside class="admin-side">
        <SpotlightCard
          class="card admin-datasource-card"
          role="region"
          spotlight-color="#ff9f0a"
        >
          <div class="admin-card-head compact">
            <div>
              <h2>{{ t('admin.sourcesTitle') }}</h2>
              <p>{{ t('admin.sourcesDesc') }}</p>
            </div>
          </div>
          <div class="admin-source-list">
            <div
              v-for="source in dataSources"
              :key="source.id"
              class="admin-source-row"
              :class="{ current: source.id === state.dataSourceId }"
            >
              <span class="admin-source-icon"><AppIcon name="database" :size="12" /></span>
              <span class="admin-source-copy">
                <strong class="admin-source-title">
                  <span class="admin-source-name-text">{{
                    formatDataSourceName(source.name, source.is_default)
                  }}</span>
                  <em v-if="source.is_default">{{ t('admin.default') }}</em>
                  <em v-if="source.id === state.dataSourceId" class="current">{{ t('admin.current') }}</em>
                </strong>
                <small>
                  {{ t('units.homes', { count: source.household_count }) }} ·
                  {{ t('units.readings', { count: source.reading_count }) }} · {{ source.id }}
                </small>
              </span>
              <span
                class="admin-import-status"
                :class="source.available ? 'completed' : 'failed'"
              >
                {{ source.available ? t('admin.available') : t('admin.missing') }}
              </span>
              <button
                v-if="!source.is_default && source.id !== state.dataSourceId"
                class="admin-source-delete"
                :class="{ confirm: confirmSourceId === source.id }"
                type="button"
                :disabled="deletingSourceId === source.id"
                :title="confirmSourceId === source.id ? t('admin.deleteConfirm') : t('admin.deleteSource')"
                @click="removeDataSource(source)"
              >
                <AppIcon :name="confirmSourceId === source.id ? 'alert' : 'close'" :size="11" />
              </button>
            </div>
            <p v-if="!dataSources.length" class="admin-empty">{{ t('admin.noSources') }}</p>
          </div>
        </SpotlightCard>

        <SpotlightCard
          class="card admin-import-card"
          role="region"
          spotlight-color="#8b5cf6"
        >
          <div class="admin-card-head compact">
            <div>
              <h2>{{ t('admin.newSourceTitle') }}</h2>
              <p>{{ t('admin.newSourceDesc') }}</p>
            </div>
          </div>

          <input
            ref="fileInput"
            class="admin-file-input"
            type="file"
            accept=".csv,text/csv"
            @change="pickImportFile"
          >
          <button
            class="admin-file-picker"
            type="button"
            :disabled="importBusy"
            @click="fileInput?.click()"
          >
            <span class="admin-file-icon"><AppIcon name="file" :size="18" /></span>
            <span>
              <strong>{{ importFile?.name || t('admin.chooseCsv') }}</strong>
              <small>
                {{ importFile ? `${(importFile.size / 1024 / 1024).toFixed(2)} MB` : t('admin.csvSupport') }}
              </small>
            </span>
          </button>

          <label v-if="!importDryRun" class="admin-source-name">
            <span>{{ t('admin.sourceName') }}</span>
            <input
              v-model.trim="importName"
              type="text"
              maxlength="60"
              :placeholder="t('admin.sourceNamePlaceholder')"
              :disabled="importBusy"
            >
          </label>

          <label class="admin-check">
            <input v-model="importDryRun" type="checkbox" :disabled="importBusy">
            <span></span>
            {{ t('admin.dryRun') }}
          </label>

          <button
            class="admin-primary full"
            type="button"
            :disabled="!importFile || importBusy"
            @click="runImport"
          >
            <span v-if="importBusy" class="spinner"></span>
            <AppIcon v-else name="database" :size="12" />
            {{ importBusy ? t('admin.processingCsv') : importDryRun ? t('admin.validateCsv') : t('admin.createImport') }}
          </button>

          <div v-if="importResult" class="admin-import-result">
            <span>{{ importResult.status === 'dry_run' ? t('admin.validationComplete') : t('admin.importComplete') }}</span>
            <p v-if="importResult.data_source_name" class="admin-import-new">
              {{ t('admin.newSourceCreated', { name: importResult.data_source_name }) }}
            </p>
            <dl>
              <div><dt>{{ t('admin.totalRows') }}</dt><dd>{{ formatNumber(importResult.total_rows) }}</dd></div>
              <div><dt>{{ t('admin.insertedRows') }}</dt><dd>{{ formatNumber(importResult.inserted_rows) }}</dd></div>
              <div><dt>{{ t('admin.duplicates') }}</dt><dd>{{ formatNumber(importResult.duplicate_rows) }}</dd></div>
              <div><dt>{{ t('admin.qualityFlagged') }}</dt><dd>{{ formatNumber(importResult.quality_flagged_rows) }}</dd></div>
            </dl>
          </div>
        </SpotlightCard>

        <SpotlightCard
          class="card admin-history-card"
          role="region"
          spotlight-color="#22c55e"
        >
          <div class="admin-card-head compact">
            <div>
              <h2>{{ t('admin.recentImports') }}</h2>
              <p>{{ t('admin.recentImportsDesc', { count: imports.length }) }}</p>
            </div>
          </div>
          <div class="admin-history-list">
            <div v-for="item in imports" :key="item.import_id" class="admin-history-row">
              <span class="admin-history-icon"><AppIcon name="file" :size="12" /></span>
              <span class="admin-history-copy">
                <strong>{{ item.filename }}</strong>
                <small>
                  {{ formatImportedAt(item.imported_at) }} · {{ t('units.rows', { count: item.inserted_rows }) }}
                </small>
              </span>
              <span class="admin-import-status" :class="item.status">
                {{ item.status === 'completed' ? t('admin.statusCompleted') : item.status === 'dry_run' ? t('admin.statusDryRun') : item.status === 'failed' ? t('admin.statusFailed') : t('admin.statusRunning') }}
              </span>
            </div>
            <p v-if="!imports.length" class="admin-empty">{{ t('admin.noImports') }}</p>
          </div>
        </SpotlightCard>
      </aside>
    </div>

    <Transition name="page-fade">
      <div v-if="showCreateUser" class="admin-modal-backdrop" @click.self="showCreateUser = false">
        <form class="admin-modal" @submit.prevent="submitCreateUser">
          <div class="admin-modal-head">
            <div>
              <span class="form-kicker">ADMIN · CREATE USER</span>
              <h2>{{ t('admin.createUserTitle') }}</h2>
            </div>
            <button type="button" :aria-label="t('common.close')" @click="showCreateUser = false">
              <AppIcon name="close" :size="14" />
            </button>
          </div>

          <div v-if="createError" class="login-error">
            <AppIcon name="alert" :size="14" />
            <span>{{ createError }}</span>
          </div>

          <label class="admin-field">
            <span>{{ t('admin.username') }}</span>
            <input v-model.trim="createForm.username" required maxlength="64" autocomplete="off">
          </label>
          <label class="admin-field">
            <span>{{ t('admin.initialPassword') }}</span>
            <input
              v-model="createForm.password"
              type="password"
              required
              minlength="6"
              maxlength="72"
              autocomplete="new-password"
            >
          </label>
          <label class="admin-field">
            <span>{{ t('admin.displayName') }}</span>
            <input v-model.trim="createForm.display_name" maxlength="120">
          </label>
          <label class="admin-field">
            <span>{{ t('admin.role') }}</span>
            <select v-model="createForm.role">
              <option value="user">{{ t('admin.roleUser') }}</option>
              <option value="admin">{{ t('admin.roleAdmin') }}</option>
            </select>
          </label>

          <div class="admin-modal-actions">
            <button type="button" class="admin-secondary" @click="showCreateUser = false">
              {{ t('common.cancel') }}
            </button>
            <button type="submit" class="admin-primary" :disabled="createBusy">
              <span v-if="createBusy" class="spinner"></span>
              <AppIcon v-else name="plus" :size="12" />
              {{ createBusy ? t('admin.creating') : t('admin.createUser') }}
            </button>
          </div>
        </form>
      </div>
    </Transition>

    <Transition name="page-fade">
      <div v-if="assignUser" class="admin-modal-backdrop" @click.self="assignUser = null">
        <section class="admin-modal assign-modal">
          <div class="admin-modal-head">
            <div>
              <span class="form-kicker">HOUSEHOLD OWNERSHIP</span>
              <h2>{{ t('admin.assignTitle', { name: assignUser.display_name || assignUser.username }) }}</h2>
            </div>
            <button type="button" :aria-label="t('common.close')" @click="assignUser = null">
              <AppIcon name="close" :size="14" />
            </button>
          </div>

          <p class="assign-note">
            {{ t('admin.assignNote') }}
          </p>

          <label class="admin-search wide">
            <AppIcon name="search" :size="12" />
            <input
              v-model.trim="assignSearch"
              type="search"
              :placeholder="t('admin.searchHomeOrId')"
            >
          </label>

          <div class="assign-selected-line">
            <span>{{ t('admin.selectedHomes', { count: assignIds.length }) }}</span>
            <button v-if="assignIds.length" type="button" @click="assignIds = []">{{ t('admin.clear') }}</button>
          </div>

          <div class="assign-household-list">
            <button
              v-for="home in visibleAssignHouseholds"
              :key="home.household_id"
              class="assign-household"
              :class="{ selected: assignIds.includes(home.household_id) }"
              type="button"
              @click="toggleAssignHousehold(home.household_id)"
            >
              <span class="home-check"><AppIcon name="check" :size="10" /></span>
              <span>
                <strong>{{ home.display_name }}</strong>
                <small>
                  #{{ home.household_id }} · {{ formatPeople(home.size_median) }}
                  · {{ home.owner_user_id ? t('admin.ownerCurrent', { id: home.owner_user_id }) : t('admin.ownerUnassigned') }}
                </small>
              </span>
            </button>
            <p v-if="!visibleAssignHouseholds.length" class="admin-empty">{{ t('sidebar.noMatchingHomes') }}</p>
          </div>
          <p v-if="assignHiddenCount" class="assign-hidden-note">
            {{ t('admin.assignHidden', { count: assignHiddenCount }) }}
          </p>
          <p v-if="assignError" class="assign-error">{{ assignError }}</p>

          <div class="admin-modal-actions">
            <button type="button" class="admin-secondary" @click="assignUser = null">
              {{ t('common.cancel') }}
            </button>
            <button
              type="button"
              class="admin-primary"
              :disabled="assignBusy"
              @click="saveAssignment"
            >
              <span v-if="assignBusy" class="spinner"></span>
              <AppIcon v-else name="check" :size="12" />
              {{ assignBusy ? t('admin.saving') : t('admin.saveOwnership') }}
            </button>
          </div>
        </section>
      </div>
    </Transition>
  </div>
</template>
