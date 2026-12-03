<script setup lang="ts">
import { computed } from 'vue'
import CompareTable from '../components/CompareTable.vue'
import RadialGaugeChart from '../components/RadialGaugeChart.vue'
import SpotlightCard from '../components/SpotlightCard.vue'
import TrendChart from '../components/TrendChart.vue'
import { t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { applianceMix } from '../utils/appliances'
import { formatKwh, formatNumber, formatPeople, formatPeriodCn } from '../utils/format'

const store = useEnergyStore()
const state = store.state
const mix = computed(() => applianceMix(state.breakdown))
const totalReadings = computed(() =>
  store.selectedHouseholds().reduce((sum, home) => sum + (home.reading_count || 0), 0)
)
const periodCoverage = computed(() => {
  const points = state.seriesData.flatMap((series) => series.points)
  const valid = points.filter((point) => point.kwh !== null).length
  return {
    total: points.length,
    valid,
    missing: points.length - valid,
    percent: points.length ? (valid / points.length) * 100 : 0
  }
})
const averagePeople = computed(() => {
  const sizes = store
    .selectedHouseholds()
    .map((home) => home.size_median)
    .filter((value): value is number => value != null)
  if (!sizes.length) return 0
  return sizes.reduce((sum, value) => sum + value, 0) / sizes.length
})
const mixCaption = computed(() => {
  if (store.granularity() === 'month' || store.granularity() === 'year') {
    const range = store.rangeParams()
    return `${formatPeriodCn(range.start)} — ${formatPeriodCn(range.end)}`
  }
  return state.rangeMode === '7d' ? t('common.last7') : t('common.last30')
})
</script>

<template>
  <div>
    <section class="analysis-strip">
      <div class="strip-stats">
        <span class="strip-stat"><span>{{ t('analysis.selected') }}</span><strong>{{ t('units.homes', { count: state.selectedIds.length }) }}</strong></span>
        <span class="strip-stat"><span>{{ t('analysis.cumulativeReadings') }}</span><strong>{{ formatNumber(totalReadings) }}</strong></span>
        <span class="strip-stat"><span>{{ t('analysis.coverage') }}</span><strong>{{ periodCoverage.percent.toFixed(1) }}%</strong></span>
      </div>
      <div class="selected-home-chips">
        <span
          v-for="home in store.selectedHouseholds()"
          :key="home.household_id"
          class="selected-home-chip"
        >
          <i :style="{ '--home-color': store.colorForHousehold(home.household_id) }"></i>
          {{ home.display_name }}
        </span>
      </div>
    </section>

    <div class="main-grid analysis-mode">
      <TrendChart :title="t('analysis.aggregateTrend')" analysis />
    </div>

    <div class="analysis-lower">
      <SpotlightCard
        class="card breakdown-detail"
        role="region"
        spotlight-color="#0a84ff"
      >
        <div class="breakdown-head">
          <div>
            <h2>{{ t('analysis.breakdownTitle') }}</h2>
            <p v-if="mix.items.length">
              {{ t('analysis.breakdownTotal', { period: mixCaption, total: formatKwh(mix.total) }) }}
            </p>
            <p v-else>{{ mixCaption }} · {{ t('analysis.noBreakdownData') }}</p>
          </div>
          <span class="micro-label">BREAKDOWN</span>
        </div>
        <div class="breakdown-list">
          <div
            v-for="item in mix.items"
            :key="item.appliance_id"
            class="breakdown-item"
            :style="{ '--breakdown-color': item.color }"
          >
            <div class="breakdown-line">
              <span><i></i>{{ item.name }}</span>
              <strong>{{ item.percent.toFixed(1) }}%</strong>
            </div>
            <div class="breakdown-track">
              <div
                class="breakdown-fill"
                :style="{ width: Math.max(item.percent, 2) + '%' }"
              ></div>
            </div>
          </div>
          <p v-if="!mix.items.length" class="breakdown-empty">
            {{ t('analysis.aggregateOnly') }}
          </p>
        </div>
      </SpotlightCard>

      <SpotlightCard
        class="card quality-card"
        role="region"
        spotlight-color="#30a46c"
      >
        <div class="quality-head">
          <h2>{{ t('analysis.coverageTitle') }}</h2>
          <p>{{ t('analysis.coverageSubtitle') }}</p>
        </div>
        <div class="quality-body">
          <div class="quality-ring">
            <RadialGaugeChart
              class="quality-ring-chart"
              :value="periodCoverage.percent"
              color="#34c759"
              track-color="rgba(66, 181, 100, 0.10)"
              :thickness="9"
              :label="t('analysis.coverageLabel')"
            />
            <div class="quality-ring-copy">
              <strong>{{ periodCoverage.percent.toFixed(1) }}%</strong>
              <span>COVERED</span>
            </div>
          </div>
          <div class="quality-rows">
            <div class="quality-row"><span>{{ t('analysis.validPeriods') }}</span><strong>{{ formatNumber(periodCoverage.valid) }}</strong></div>
            <div class="quality-row"><span>{{ t('analysis.missingPeriods') }}</span><strong>{{ formatNumber(periodCoverage.missing) }}</strong></div>
            <div class="quality-row"><span>{{ t('analysis.coveredHomes') }}</span><strong>{{ t('units.homes', { count: state.selectedIds.length }) }}</strong></div>
            <div class="quality-row"><span>{{ t('analysis.avgPeople') }}</span><strong>{{ formatPeople(averagePeople) }}</strong></div>
          </div>
        </div>
      </SpotlightCard>
    </div>

    <CompareTable variant="analysis" />
  </div>
</template>
