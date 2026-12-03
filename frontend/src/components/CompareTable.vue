<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { formatKwh, formatPeople, formatTemp } from '../utils/format'
import SpotlightCard from './SpotlightCard.vue'

const props = withDefaults(
  defineProps<{
    variant?: 'overview' | 'analysis'
  }>(),
  { variant: 'overview' }
)

const store = useEnergyStore()
const state = store.state

const rows = computed(() => {
  const homes = store.selectedHouseholds()
  const allAvg = state.households.length
    ? state.households.reduce((sum, home) => sum + (home.avg_daily_kwh || 0), 0) /
      state.households.length
    : 1
  const maxAvg = Math.max(...homes.map((home) => home.avg_daily_kwh || 0), 0.001)
  return homes
    .slice()
    .sort((a, b) => (b.avg_daily_kwh || 0) - (a.avg_daily_kwh || 0))
    .map((home) => {
      const avg = home.avg_daily_kwh || 0
      const series = state.seriesData.find((item) => item.household_id === home.household_id)
      const total = series
        ? series.points.reduce((sum, point) => sum + (point.kwh || 0), 0)
        : 0
      const delta = allAvg ? ((avg - allAvg) / allAvg) * 100 : 0
      return {
        home,
        color: store.colorForHousehold(home.household_id),
        avg,
        total,
        barWidth: Math.max(6, (avg / maxAvg) * 100),
        delta,
        deltaLabel: `${delta >= 0 ? '+' : ''}${delta.toFixed(0)}%`
      }
    })
})

const subtitle = computed(() => {
  const homes = store.selectedHouseholds()
  if (!homes.length) return t('compare.subtitleEmpty')
  const temperatures = homes
    .map((home) => home.avg_temp_c)
    .filter((value): value is number => value != null)
  const span = temperatures.length ? Math.max(...temperatures) - Math.min(...temperatures) : 0
  return t('compare.subtitle', {
    count: state.selectedIds.length,
    span: span.toFixed(1)
  })
})
</script>

<template>
  <SpotlightCard
    class="card compare-card"
    :class="{ 'analysis-compare': props.variant === 'analysis' }"
    role="region"
    spotlight-color="#22c55e"
    :aria-label="t('compare.aria')"
  >
    <div class="compare-header">
      <div>
        <h2>{{ props.variant === 'analysis' ? t('compare.titleAnalysis') : t('compare.titleOverview') }}</h2>
        <p>{{ props.variant === 'analysis' ? t('compare.subtitleAnalysis') : subtitle }}</p>
      </div>
      <span class="micro-label">
        {{ props.variant === 'analysis' ? `${state.selectedIds.length} SELECTED` : t('compare.microUpTo5') }}
      </span>
    </div>
    <div class="table-scroll">
      <table class="compare-table">
        <thead>
          <tr>
            <th>{{ t('compare.home') }}</th>
            <th>{{ t('compare.people') }}</th>
            <th>{{ t('compare.dailyAverage') }}</th>
            <th>{{ t('compare.avgTemp') }}</th>
            <th>{{ t('compare.vsAverage') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.home.household_id">
            <td>
              <span class="table-home">
                <span class="table-home-dot" :style="{ '--home-color': row.color }"></span>
                <span class="table-home-name">{{ row.home.display_name }}</span>
              </span>
            </td>
            <td>{{ formatPeople(row.home.size_median) }}</td>
            <td>
              <span class="table-bar" :style="{ '--home-color': row.color }">
                <span :style="{ width: row.barWidth + '%' }"></span>
              </span>
              {{ formatKwh(row.avg) }}
            </td>
            <td>{{ formatTemp(row.home.avg_temp_c) }}</td>
            <td>
              <span
                class="tiny-trend"
                :class="{ low: row.delta < 0, high: row.delta > 8 }"
              >{{ row.deltaLabel }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </SpotlightCard>
</template>
