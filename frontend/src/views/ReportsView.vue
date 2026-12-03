<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import SpotlightCard from '../components/SpotlightCard.vue'
import { t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { formatKwh, formatPeople, formatPeriodCn } from '../utils/format'

const store = useEnergyStore()
const state = store.state
const reportGranularity = ref<'month' | 'year'>('month')

const periodLabel = computed(() => {
  const range = store.rangeParams()
  return `${formatPeriodCn(range.start)} — ${formatPeriodCn(range.end)}`
})

function exportReport(): void {
  void store.exportReport(reportGranularity.value)
}

const rows = computed(() => {
  const allAvg = state.households.length
    ? state.households.reduce((sum, home) => sum + (home.avg_daily_kwh || 0), 0) /
      state.households.length
    : 1
  return store
    .selectedHouseholds()
    .slice()
    .sort((a, b) => (b.avg_daily_kwh || 0) - (a.avg_daily_kwh || 0))
    .map((home) => {
      const series = state.seriesData.find((item) => item.household_id === home.household_id)
      const total = series
        ? series.points.reduce((sum, point) => sum + (point.kwh || 0), 0)
        : 0
      const delta = allAvg ? (((home.avg_daily_kwh || 0) - allAvg) / allAvg) * 100 : 0
      return {
        home,
        total,
        deltaLabel: `${delta >= 0 ? '+' : ''}${delta.toFixed(0)}%`
      }
    })
})
</script>

<template>
  <div>
    <section class="reports-layout">
      <SpotlightCard
        class="card report-main"
        role="region"
        spotlight-color="#0a84ff"
      >
        <div class="report-head">
          <div>
            <h2>{{ t('reports.title') }}</h2>
            <p>{{ t('reports.subtitle') }}</p>
          </div>
          <span class="report-period">{{ periodLabel }}</span>
        </div>

        <div class="report-hero">
          <div class="report-doc-icon">
            <AppIcon name="file" :size="27" />
          </div>
          <div class="report-doc-copy">
            <h3>consumption_report.csv</h3>
            <p>
              {{ t('reports.docDesc', {
                count: state.selectedIds.length,
                period: periodLabel
              }) }}
            </p>
            <div class="report-home-chips">
              <span
                v-for="home in store.selectedHouseholds()"
                :key="'report-' + home.household_id"
                class="report-home-chip"
              >
                <i :style="{ '--home-color': store.colorForHousehold(home.household_id) }"></i>
                {{ home.display_name }}
              </span>
            </div>
          </div>
        </div>

        <div class="table-scroll">
          <table class="report-table">
            <thead>
              <tr>
                <th>{{ t('reports.home') }}</th>
                <th>{{ t('reports.peopleMedian') }}</th>
                <th>{{ t('reports.rangeEnergy') }}</th>
                <th>{{ t('reports.perCapita') }}</th>
                <th>{{ t('reports.vsAverage') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in rows" :key="'report-row-' + row.home.household_id">
                <td>{{ row.home.display_name }}</td>
                <td>{{ formatPeople(row.home.size_median) }}</td>
                <td>{{ formatKwh(row.total) }} kWh</td>
                <td>
                  {{ formatKwh(row.total / Math.max(row.home.size_median || 1, 1)) }} kWh
                </td>
                <td>{{ row.deltaLabel }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="export-row">
          <div class="segmented" role="group" :aria-label="t('reports.granularityAria')">
            <button
              class="segment-button"
              :class="{ active: reportGranularity === 'month' }"
              type="button"
              @click="reportGranularity = 'month'"
            >
              {{ t('reports.monthly') }}
            </button>
            <button
              class="segment-button"
              :class="{ active: reportGranularity === 'year' }"
              type="button"
              @click="reportGranularity = 'year'"
            >
              {{ t('reports.annual') }}
            </button>
          </div>
          <span class="export-note">
            {{ t('reports.exportNote') }}
          </span>
          <button class="export-button" type="button" @click="exportReport">
            <AppIcon name="download" :size="13" />
            {{ t('reports.exportCsv') }}
          </button>
        </div>
      </SpotlightCard>

      <aside class="reports-side">
        <SpotlightCard
          class="source-card"
          role="region"
          spotlight-color="#0a84ff"
        >
          <div class="source-head">
            <span class="source-title">
              <AppIcon name="server" :size="14" />
              {{ t('reports.source') }}
            </span>
            <span class="source-state" :class="{ live: state.connected }">
              {{ state.connected ? t('reports.connected') : t('reports.pending') }}
            </span>
          </div>
          <p>
            {{ t('reports.sourceDesc') }}
          </p>
          <button
            class="source-button"
            type="button"
            :disabled="state.loading"
            @click="store.refreshData()"
          >
            {{ state.loading ? t('reports.syncing') : t('common.refresh') }}
          </button>
        </SpotlightCard>

        <SpotlightCard
          class="card recent-card"
          role="region"
          spotlight-color="#8b5cf6"
        >
          <h2>{{ t('reports.recent') }}</h2>
          <div v-for="item in state.recentReports" :key="item.name" class="recent-row">
            <span class="recent-icon"><AppIcon name="file" :size="12" /></span>
            <span class="recent-copy">
              <strong>{{ item.name }}</strong>
              <span>{{ item.time === 'justNow' ? t('common.justNow') : item.time }}</span>
            </span>
            <span class="recent-size">{{ item.size }}</span>
          </div>
        </SpotlightCard>
      </aside>
    </section>
  </div>
</template>
