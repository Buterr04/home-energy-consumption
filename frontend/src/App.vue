<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import AppIcon from './components/AppIcon.vue'
import AppSidebar from './components/AppSidebar.vue'
import LanguageSwitch from './components/LanguageSwitch.vue'
import LoginScreen from './components/LoginScreen.vue'
import { RANGE_OPTIONS, useEnergyStore } from './stores/energy'
import { t } from './i18n'
import { formatPeriodCn } from './utils/format'

const store = useEnergyStore()
const state = store.state
const route = useRoute()
const router = useRouter()
const contentScroll = ref<HTMLElement | null>(null)

const currentLabel = computed(() => t(String(route.meta.labelKey || 'nav.overview')))
const showRangeControls = computed(
  () =>
    route.path === '/overview' ||
    route.path === '/analysis' ||
    route.path === '/reports'
)
const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return t('greeting.late')
  if (hour < 12) return t('greeting.morning')
  if (hour < 18) return t('greeting.afternoon')
  return t('greeting.evening')
})
const userName = computed(
  () => state.user?.display_name || state.user?.username || t('header.currentUser')
)
const pageTitle = computed(() => {
  const keys: Record<string, string> = {
    '/overview': 'header.title.overview',
    '/analysis': 'header.title.analysis',
    '/predict': 'header.title.predict',
    '/reports': 'header.title.reports',
    '/admin': 'header.title.admin'
  }
  const key = keys[route.path]
  return key ? t(key, { greeting: greeting.value }) : t('header.title.fallback')
})
const headerSubtitle = computed(() => {
  if (route.path === '/overview') {
    return t('header.subtitle.overview', {
      name: userName.value,
      count: state.selectedIds.length,
      date: formatPeriodCn(store.activeEndDate())
    })
  }
  if (route.path === '/analysis') {
    return t('header.subtitle.analysis')
  }
  if (route.path === '/predict') {
    return t('header.subtitle.predict')
  }
  if (route.path === '/admin') {
    return t('header.subtitle.admin')
  }
  return t('header.subtitle.reports')
})
const rangeHint = computed(() => formatPeriodCn(store.activeEndDate()))
const isAdmin = computed(() => state.user?.role === 'admin')

watch(
  () => route.fullPath,
  async () => {
    await nextTick()
    contentScroll.value?.scrollTo({ top: 0 })
  }
)

function goPredict(): void {
  void router.push('/predict')
}
</script>

<template>
  <div class="ipad-stage">
    <div class="ambient-orb orb-a"></div>
    <div class="ambient-orb orb-b"></div>
    <div class="ambient-orb orb-c"></div>

    <LoginScreen v-if="!state.connected" />

    <section
      v-else
      class="ipad-shell"
      :aria-label="t('app.title')"
    >
      <AppSidebar />

      <section class="content">
        <header class="content-header">
          <div class="header-copy">
            <div class="header-line">
              <div class="breadcrumb">
                <span>WattHome</span>
                <span>/</span>
                <b>{{ currentLabel }}</b>
              </div>
              <LanguageSwitch class="header-language" />
            </div>
            <h1 class="header-title">{{ pageTitle }}</h1>
            <p class="header-subtitle">{{ headerSubtitle }}</p>
          </div>

          <div class="header-actions">
            <span class="data-chip">
              <span
                class="status-dot"
                :class="{ live: state.loading }"
              ></span>
              <span>{{ state.loading ? t('header.syncLoading') : t('header.synced') }}</span>
            </span>
            <span v-if="isAdmin" class="role-chip">ADMIN</span>
            <div v-if="state.connected && showRangeControls" class="segmented" :aria-label="t('header.rangeAria')">
              <button
                v-for="option in RANGE_OPTIONS"
                :key="option.id"
                class="segment-button"
                :class="{ active: state.rangeMode === option.id }"
                type="button"
                :title="rangeHint"
                @click="store.setRange(option.id)"
              >
                {{ option.label }}
              </button>
            </div>
            <button
              v-if="route.path === '/reports' || route.path === '/admin'"
              class="ghost-button"
              type="button"
              :disabled="state.loading"
              @click="store.refreshData()"
            >
              <AppIcon name="refresh" :size="13" />
              {{ t('header.refresh') }}
            </button>
            <button
              v-if="route.path !== '/predict' && route.path !== '/admin'"
              class="primary-button"
              type="button"
              @click="goPredict"
            >
              <AppIcon name="sparkles" :size="14" />
              {{ t('header.smartForecast') }}
            </button>
            <button
              v-else-if="route.path === '/predict'"
              class="primary-button"
              type="button"
              @click="router.push('/overview')"
            >
              <AppIcon name="layout" :size="14" />
              {{ t('header.backOverview') }}
            </button>
          </div>
        </header>

        <div ref="contentScroll" class="content-scroll">
          <RouterView v-slot="{ Component }">
            <Transition name="page-fade" mode="out-in">
              <component :is="Component" :key="route.path" />
            </Transition>
          </RouterView>
        </div>
      </section>
    </section>

    <Transition name="page-fade">
      <div
        v-if="state.toast.visible"
        class="toast"
        :class="state.toast.tone"
        aria-live="polite"
      >
        <AppIcon
          :name="state.toast.tone === 'warn' ? 'info' : 'checkCircle'"
          :size="13"
        />
        <span>{{ state.toast.message }}</span>
      </div>
    </Transition>
  </div>
</template>
