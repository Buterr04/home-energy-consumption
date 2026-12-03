<script setup lang="ts">
import { computed } from 'vue'
import ApplianceDonut from '../components/ApplianceDonut.vue'
import AppIcon from '../components/AppIcon.vue'
import CompareTable from '../components/CompareTable.vue'
import InsightList from '../components/InsightList.vue'
import MetricCard, { type DashboardMetric } from '../components/MetricCard.vue'
import RadialGaugeChart from '../components/RadialGaugeChart.vue'
import SpotlightCard from '../components/SpotlightCard.vue'
import TrendChart from '../components/TrendChart.vue'
import { t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { buildChart } from '../utils/chart'
import { formatPeriodCn } from '../utils/format'

const store = useEnergyStore()
const state = store.state

const chart = computed(() =>
  buildChart(state.seriesData, state.averageData, store.granularity())
)

const metrics = computed<DashboardMetric[]>(() => {
  const homes = store.selectedHouseholds()
  const avgDaily = homes.length
    ? homes.reduce((sum, home) => sum + (home.avg_daily_kwh || 0), 0) / homes.length
    : 0
  const combined = chart.value.avgValues.filter((value): value is number => value !== null)
  const peakValue = combined.length ? Math.max(...combined) : 0
  const temperature = homes.length
    ? homes.reduce((sum, home) => sum + (home.avg_temp_c || 0), 0) / homes.length
    : 0
  const splitIndex = Math.max(1, Math.floor(combined.length / 2))
  const firstHalf = combined.slice(0, splitIndex)
  const secondHalf = combined.slice(splitIndex)
  const firstAvg = firstHalf.length
    ? firstHalf.reduce((sum, value) => sum + value, 0) / firstHalf.length
    : 0
  const secondAvg = secondHalf.length
    ? secondHalf.reduce((sum, value) => sum + value, 0) / secondHalf.length
    : 0
  const delta = firstAvg ? ((secondAvg - firstAvg) / firstAvg) * 100 : 0
  const unit = store.granularity()
  const aggregated = unit === 'month' || unit === 'year'
  const peakLabel =
    unit === 'year'
      ? t('overview.peakYear')
      : unit === 'month'
        ? t('overview.peakMonth')
        : t('overview.peakRange')
  const peakTrend =
    unit === 'year'
      ? t('overview.trendYearly')
      : unit === 'month'
        ? t('overview.trendMonthly')
        : t('overview.trendDailyPeak')
  const allPoints = state.seriesData.flatMap((series) => series.points)
  const validPoints = allPoints.filter((point) => point.kwh !== null).length
  const coverage = allPoints.length ? (validPoints / allPoints.length) * 100 : 0

  return [
    {
      label: t('overview.metricSelectedDaily'),
      value: avgDaily.toFixed(2),
      unit: 'kWh',
      icon: 'bolt',
      color: '#0a84ff',
      soft: '#eaf4ff',
      trend: `${delta <= 0 ? '↓ ' : '↑ '}${Math.abs(delta).toFixed(1)}%`,
      tone: delta <= 0 ? 'good' : 'warn',
      note: t('overview.metricProfileAvg')
    },
    {
      label: peakLabel,
      value: peakValue.toFixed(aggregated ? 0 : 2),
      unit: 'kWh',
      icon: 'activity',
      color: '#ff9f0a',
      soft: '#fff5e6',
      trend: peakTrend,
      tone: '',
      note: chart.value.peakPoint
        ? formatPeriodCn(chart.value.peakPoint.period)
        : t('overview.noteNoData')
    },
    {
      label: t('overview.metricAvgTemp'),
      value: temperature.toFixed(1),
      unit: '°C',
      icon: 'thermometer',
      color: '#30a46c',
      soft: '#ebf9f1',
      trend:
        state.rangeMode === '5y'
          ? t('common.allYears')
          : state.rangeMode === '12m'
            ? t('common.yearRange')
            : state.rangeMode === '7d'
              ? t('common.last7')
              : t('common.last30'),
      tone: '',
      note: t('overview.noteSelectedProfile')
    },
    {
      label: t('overview.metricCoverage'),
      value: coverage.toFixed(1),
      unit: '%',
      icon: 'shield',
      color: '#8b5cf6',
      soft: '#f3efff',
      trend: `${validPoints}/${allPoints.length}`,
      tone: coverage >= 95 ? 'good' : coverage >= 80 ? '' : 'warn',
      note: t('overview.noteCoverage')
    }
  ]
})

const sparklineValues = computed(() =>
  chart.value.avgValues.filter((value): value is number => value !== null)
)

const averageAccessible = computed(() => {
  const values = state.households
    .map((home) => home.avg_daily_kwh)
    .filter((value): value is number => value != null)
  if (!values.length) return 0
  return values.reduce((sum, value) => sum + value, 0) / values.length
})
const averageSelected = computed(() => {
  const values = store
    .selectedHouseholds()
    .map((home) => home.avg_daily_kwh)
    .filter((value): value is number => value != null)
  if (!values.length) return 0
  return values.reduce((sum, value) => sum + value, 0) / values.length
})
const relativeUsage = computed(() =>
  averageAccessible.value
    ? (averageSelected.value / averageAccessible.value) * 100
    : 0
)
const relativeDelta = computed(() => relativeUsage.value - 100)
const scoreValue = computed(() => Math.min(100, Math.max(0, relativeUsage.value)))
const relativeTitle = computed(() => {
  if (!averageAccessible.value) return t('overview.relativeWaiting')
  if (relativeUsage.value < 95) return t('overview.relativeBelow')
  if (relativeUsage.value > 105) return t('overview.relativeAbove')
  return t('overview.relativeNear')
})
const validPeriodCount = computed(
  () =>
    state.seriesData
      .flatMap((series) => series.points)
      .filter((point) => point.kwh !== null).length
)
</script>

<template>
  <div>
    <section class="metrics-grid" :aria-label="t('overview.metricsAria')">
      <MetricCard
        v-for="metric in metrics"
        :key="metric.label"
        :metric="metric"
        :sparkline-values="sparklineValues"
      />
    </section>

    <div class="main-grid">
      <TrendChart />

      <aside class="rail">
        <SpotlightCard
          class="score-card"
          role="region"
          spotlight-color="#b9e56d"
          :aria-label="t('overview.scoreAria')"
        >
          <div class="score-head">
            <span class="score-label">
              <AppIcon name="leaf" :size="13" />
              {{ t('overview.relativeEnergy') }}
            </span>
            <span class="score-pill">{{ t('overview.currentRange') }}</span>
          </div>
          <div class="score-body">
            <div class="score-ring">
              <RadialGaugeChart
                class="score-ring-chart"
                :value="scoreValue"
                color="#b9e56d"
                track-color="rgba(255, 255, 255, 0.12)"
                :thickness="6"
                glow
                :label="t('overview.relativeLevel')"
              />
              <div class="score-ring-copy">
                <strong>{{ relativeUsage ? relativeUsage.toFixed(0) : '—' }}</strong>
                <span>% AVG</span>
              </div>
            </div>
            <div class="score-copy">
              <h3>{{ relativeTitle }}</h3>
              <p>
                {{ t('overview.scoreCopy', {
                  selected: averageSelected.toFixed(2),
                  accessible: averageAccessible.toFixed(2)
                }) }}
              </p>
              <span class="score-chip">
                <AppIcon name="arrowUp" :size="9" />
                {{ relativeDelta >= 0 ? '+' : '' }}{{ relativeDelta.toFixed(1) }}%
              </span>
            </div>
          </div>
          <div class="score-foot">
            <span>
              {{ t('overview.peakInRange') }}
              <strong>
                {{ chart.peakPoint ? formatPeriodCn(chart.peakPoint.period) : '—' }}
              </strong>
            </span>
            <span>{{ t('overview.validPeriods') }} <strong>{{ validPeriodCount }}</strong></span>
          </div>
        </SpotlightCard>

        <ApplianceDonut />
      </aside>
    </div>

    <div class="bottom-grid">
      <CompareTable />
      <InsightList />
    </div>
  </div>
</template>
