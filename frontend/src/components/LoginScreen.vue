<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { formatDataSourceName } from '../utils/format'
import AppIcon from './AppIcon.vue'
import LanguageSwitch from './LanguageSwitch.vue'
import SpotlightCard from './SpotlightCard.vue'

const store = useEnergyStore()
const state = store.state
const usernameInput = ref<HTMLInputElement | null>(null)
const passwordVisible = ref(false)
const sourcesLoading = ref(false)
const form = reactive({
  dataSource: state.dataSourceId,
  username: '',
  password: ''
})

async function refreshSources(): Promise<void> {
  if (sourcesLoading.value) return
  sourcesLoading.value = true
  try {
    await store.loadDataSources()
    form.dataSource = state.dataSourceId
  } finally {
    sourcesLoading.value = false
  }
}

async function submit(): Promise<void> {
  if (state.apiBusy || state.authStatus === 'connecting') return
  if (!form.dataSource) {
    store.notify(t('login.chooseDataSource'), 'warn')
    return
  }
  await store.connectApi(
    state.apiBase,
    form.username,
    form.password,
    form.dataSource
  )
}

onMounted(async () => {
  await refreshSources()
  if (window.matchMedia('(min-width: 961px)').matches) {
    usernameInput.value?.focus()
  }
})
</script>

<template>
  <main class="login-page">
    <LanguageSwitch class="login-language" />

    <section class="login-brand-panel">
      <div class="login-brand-head">
        <div class="login-logo">
          <AppIcon name="bolt" :size="27" />
        </div>
        <div>
          <strong>WattHome</strong>
          <span>Household Energy Intelligence</span>
        </div>
      </div>

      <div class="login-brand-copy">
        <span class="login-kicker">ENERGY · INSIGHT · FORECAST</span>
        <h1>{{ t('login.heroLine1') }}<br>{{ t('login.heroLine2') }}</h1>
        <p>{{ t('login.heroDesc') }}</p>
      </div>

      <SpotlightCard
        class="login-visual"
        spotlight-color="#4aa8ff"
        aria-hidden="true"
      >
        <div class="login-visual-head">
          <span>{{ t('login.householdLoad') }}</span>
          <span class="login-live"><i></i>LIVE</span>
        </div>
        <svg viewBox="0 0 430 140">
          <defs>
            <linearGradient id="loginArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#4aa8ff" stop-opacity="0.44" />
              <stop offset="100%" stop-color="#4aa8ff" stop-opacity="0" />
            </linearGradient>
          </defs>
          <path
            d="M0 105 C38 93 52 54 88 64 C126 75 139 110 176 88 C210 68 225 28 262 45 C301 63 310 105 347 79 C376 59 395 48 430 34 L430 140 L0 140 Z"
            fill="url(#loginArea)"
          />
          <path
            d="M0 105 C38 93 52 54 88 64 C126 75 139 110 176 88 C210 68 225 28 262 45 C301 63 310 105 347 79 C376 59 395 48 430 34"
            fill="none"
            stroke="#90c9ff"
            stroke-width="2.2"
            stroke-linecap="round"
          />
          <circle cx="262" cy="45" r="4" fill="#fff" stroke="#59adff" stroke-width="2" />
        </svg>
        <div class="login-visual-stats">
          <div><span>{{ t('login.trendAnalysis') }}</span><strong>Real-time</strong></div>
          <div><span>{{ t('login.modelInference') }}</span><strong>Offline</strong></div>
          <div><span>{{ t('login.accessControl') }}</span><strong>{{ t('login.roleIsolation') }}</strong></div>
        </div>
      </SpotlightCard>

      <ul class="login-features">
        <li><AppIcon name="chart" :size="15" /><span>{{ t('login.feature1') }}</span></li>
        <li><AppIcon name="sparkles" :size="15" /><span>{{ t('login.feature2') }}</span></li>
        <li><AppIcon name="shield" :size="15" /><span>{{ t('login.feature3') }}</span></li>
      </ul>

      <p class="login-brand-foot">{{ t('login.footer') }}</p>
    </section>

    <section class="login-form-panel">
      <SpotlightCard
        as="form"
        class="login-form"
        spotlight-color="#0a84ff"
        @submit.prevent="submit"
      >
        <div class="login-form-head">
          <span class="login-form-eyebrow">WELCOME BACK</span>
          <h2>{{ t('login.title') }}</h2>
          <p>{{ t('login.description') }}</p>
        </div>

        <div v-if="state.apiError" class="login-error" role="alert">
          <AppIcon name="alert" :size="15" />
          <span>{{ state.apiError }}</span>
        </div>

        <label class="login-field">
          <span>{{ t('login.dataSource') }}</span>
          <div class="login-input login-select" :class="{ loading: sourcesLoading }">
            <AppIcon name="server" :size="15" />
            <select
              v-model="form.dataSource"
              required
              :disabled="
                state.apiBusy ||
                state.authStatus === 'connecting' ||
                sourcesLoading ||
                !state.dataSources.length
              "
            >
              <option v-if="!state.dataSources.length" value="">{{ t('login.noDataSource') }}</option>
              <option
                v-for="source in state.dataSources"
                :key="source.id"
                :value="source.id"
                :disabled="!source.available"
              >
                {{ formatDataSourceName(source.name, source.is_default) }} ·
                {{ t('units.homes', { count: source.household_count }) }}{{
                  source.available ? '' : t('login.fileMissing')
                }}
              </option>
            </select>
          </div>
        </label>

        <button
          class="login-source-refresh"
          type="button"
          :disabled="sourcesLoading || state.apiBusy"
          @click="refreshSources"
        >
          <AppIcon name="sparkles" :size="11" />
          {{ sourcesLoading ? t('login.loadingSources') : t('login.refreshSources') }}
        </button>

        <label class="login-field">
          <span>{{ t('login.username') }}</span>
          <div class="login-input">
            <AppIcon name="home" :size="15" />
            <input
              ref="usernameInput"
              v-model.trim="form.username"
              type="text"
              autocomplete="username"
              :placeholder="t('login.usernamePlaceholder')"
              required
              :disabled="state.apiBusy || state.authStatus === 'connecting'"
            >
          </div>
        </label>

        <label class="login-field">
          <span>{{ t('login.password') }}</span>
          <div class="login-input">
            <AppIcon name="shield" :size="15" />
            <input
              v-model="form.password"
              :type="passwordVisible ? 'text' : 'password'"
              autocomplete="current-password"
              :placeholder="t('login.passwordPlaceholder')"
              required
              :disabled="state.apiBusy || state.authStatus === 'connecting'"
            >
            <button
              class="login-eye"
              type="button"
              :aria-label="passwordVisible ? t('login.hidePassword') : t('login.showPassword')"
              @click="passwordVisible = !passwordVisible"
            >
              <AppIcon :name="passwordVisible ? 'eyeOff' : 'eye'" :size="15" />
            </button>
          </div>
        </label>

        <button
          class="login-submit"
          type="submit"
          :disabled="state.apiBusy || state.authStatus === 'connecting'"
        >
          <span
            v-if="state.apiBusy || state.authStatus === 'connecting'"
            class="spinner"
          ></span>
          <AppIcon v-else name="arrowRight" :size="15" />
          {{
            state.apiBusy
              ? t('login.submitting')
              : state.authStatus === 'connecting'
                ? t('common.initializing')
                : t('login.submit')
          }}
        </button>

        <div class="login-session-note">
          <span class="status-dot" :class="{ live: state.authStatus === 'connecting' }"></span>
          <span v-if="state.authStatus === 'connecting'">{{ t('login.restoreNote') }}</span>
          <span v-else-if="state.authStatus === 'offline'">{{ t('login.offlineNote') }}</span>
          <span v-else>{{ t('login.sessionNote') }}</span>
        </div>
      </SpotlightCard>
    </section>
  </main>
</template>
