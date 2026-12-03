<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { applianceMix } from '../utils/appliances'
import { buildChart } from '../utils/chart'
import { formatKwh, formatPeriodCn } from '../utils/format'
import AppIcon from './AppIcon.vue'
import SpotlightCard from './SpotlightCard.vue'

const store = useEnergyStore()
const state = store.state

const insights = computed(() => {
  const mix = applianceMix(state.breakdown).items
  const top = mix.slice(0, 2)
  const chart = buildChart(state.seriesData, state.averageData, store.granularity())
  const allAvg = state.households.length
    ? state.households.reduce((sum, home) => sum + (home.avg_daily_kwh || 0), 0) /
      state.households.length
    : 1
  const highest = store
    .selectedHouseholds()
    .slice()
    .sort((a, b) => (b.avg_daily_kwh || 0) - (a.avg_daily_kwh || 0))[0]
  const highestDelta = highest && allAvg
    ? (((highest.avg_daily_kwh || 0) - allAvg) / allAvg) * 100
    : 0
  const totalText = top.length
    ? t('insight.mixTitle', {
        top1: top[0].name,
        top2: top[1] ? top[1].name : t('insight.mixFallback'),
        percent: (top[0].percent + (top[1]?.percent || 0)).toFixed(0)
      })
    : t('insight.mixCalculating')

  return [
    {
      title: totalText,
      detail: t('insight.mixDetail'),
      icon: 'bolt',
      color: '#0a84ff'
    },
    {
      title: highest
        ? t('insight.highestTitle', { home: highest.display_name })
        : t('insight.waitingTitle'),
      detail: highest
        ? t('insight.highestDetail', {
            kwh: formatKwh(highest.avg_daily_kwh),
            delta: `${highestDelta >= 0 ? '+' : ''}${highestDelta.toFixed(0)}`
          })
        : t('insight.waitingDetail'),
      icon: 'home',
      color: '#ff9f0a'
    },
    {
      title: chart.peakPoint
        ? t('insight.peakTitle', { period: formatPeriodCn(chart.peakPoint.period) })
        : t('insight.emptyTitle'),
      detail: chart.peakPoint
        ? t('insight.peakDetail', { kwh: formatKwh(chart.peakPoint.value) })
        : t('insight.emptyDetail'),
      icon: 'activity',
      color: '#8b5cf6'
    }
  ]
})
</script>

<template>
  <SpotlightCard
    class="card insight-card"
    role="region"
    spotlight-color="#8b5cf6"
    :aria-label="t('insight.aria')"
  >
    <div class="insight-head">
      <div>
        <h2>{{ t('insight.title') }}</h2>
        <p>{{ t('insight.subtitle') }}</p>
      </div>
      <span class="spark-badge"><AppIcon name="sparkles" :size="14" /></span>
    </div>
    <div class="insight-list">
      <div
        v-for="insight in insights"
        :key="insight.title"
        class="insight-item"
        :style="{ '--insight-color': insight.color }"
      >
        <span class="insight-icon"><AppIcon :name="insight.icon" :size="12" /></span>
        <span>
          <strong>{{ insight.title }}</strong>
          <span>{{ insight.detail }}</span>
        </span>
      </div>
    </div>
  </SpotlightCard>
</template>
