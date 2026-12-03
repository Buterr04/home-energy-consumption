<script setup lang="ts">
import { computed, onMounted } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import DailyProfileChart from '../components/DailyProfileChart.vue'
import SpotlightCard from '../components/SpotlightCard.vue'
import { t } from '../i18n'
import { useEnergyStore } from '../stores/energy'
import { formatKwh, formatNumber, formatPeople, formatPeriodCn } from '../utils/format'

const store = useEnergyStore()
const state = store.state

const selectedHousehold = computed(
  () =>
    state.households.find(
      (home) => home.household_id === state.prediction.householdId
    ) ?? null
)

const prediction = computed(() => state.prediction.lastPrediction)
const months = computed(() => prediction.value?.months ?? [])

const nextMonth = computed(() => months.value[0] ?? null)

const selectedMonthData = computed(() => {
  const list = months.value
  if (!list.length) return null
  return (
    list.find((month) => month.period === state.prediction.selectedMonth) ??
    list[0]
  )
})

const anchorDate = computed(() => {
  const result = prediction.value
  if (!result?.last_reading_date) return '—'
  return formatPeriodCn(result.last_reading_date)
})

const segmentLabel = computed(() => {
  const result = prediction.value
  if (!result) return '—'
  return t('predict.anchorAfter', { date: formatPeriodCn(result.anchor_month ?? '') })
})

// The API reports warnings in English; translate the ones the UI can show.
const WARNING_TEXT: Array<[string, string]> = [
  ['no hourly readings', 'predict.warning.noHourly'],
  ['no history before this month', 'predict.warning.noHistory'],
  ['Open-Meteo was unreachable', 'predict.warning.weather'],
  ['very few readings', 'predict.warning.fewReadings'],
]

function localizeWarning(warning: string): string {
  const match = WARNING_TEXT.find(([needle]) => warning.includes(needle))
  return match ? t(match[1]) : warning
}

const visibleWarnings = computed(() => {
  const warnings = prediction.value?.warnings ?? []
  const noCurve = Boolean(
    selectedMonthData.value &&
      !selectedMonthData.value.average_daily_power_curve_kw.length
  )
  return warnings
    // The empty state below already explains the missing curve.
    .filter((warning) => !(noCurve && warning.includes('no hourly readings')))
    .map(localizeWarning)
})

const modelSummary = computed(() => {
  const info = state.modelInfo
  if (!info.version) return ''
  const mae = info.metrics?.mae
  return mae != null
    ? t('predict.modelSummary', {
        version: info.version,
        mae: Number(mae).toFixed(2)
      })
    : t('predict.modelName', { version: info.version })
})

function onHouseholdChange(event: Event): void {
  const householdId = Number((event.target as HTMLSelectElement).value)
  if (Number.isFinite(householdId)) {
    store.selectPredictionHousehold(householdId)
    void store.runPrediction()
  }
}

onMounted(() => {
  if (!state.connected) return
  if (state.prediction.householdId === null && state.households.length) {
    store.selectPredictionHousehold(state.households[0].household_id)
  }
  if (state.prediction.lastPrediction === null && !state.prediction.loading) {
    void store.runPrediction()
  }
})
</script>

<template>
  <div class="predict-page">
    <section class="predict-layout">
      <SpotlightCard
        class="predict-form-card"
        role="region"
        spotlight-color="#8b5cf6"
      >
        <span class="form-kicker">
          <AppIcon name="sparkles" :size="10" />
          REFIT · 2-STAGE FORECAST
        </span>
        <h2>{{ t('predict.title') }}</h2>
        <p>
          {{ t('predict.description') }}
        </p>

        <div class="form-grid">
          <div class="field-group form-span-2">
            <label class="field-label" for="predict-household">{{ t('predict.household') }}</label>
            <div class="select-wrap">
              <select
                id="predict-household"
                :value="state.prediction.householdId ?? ''"
                @change="onHouseholdChange"
              >
                <option disabled value="">{{ t('predict.selectHousehold') }}</option>
                <option
                  v-for="home in state.households"
                  :key="home.household_id"
                  :value="home.household_id"
                >
                  {{ home.display_name }}
                </option>
              </select>
              <span class="select-chevron"><AppIcon name="chevronDown" :size="12" /></span>
            </div>
            <p v-if="selectedHousehold" class="predict-household-meta">
              {{ t('predict.householdMeta', {
                people: formatPeople(selectedHousehold.size_median),
                start: formatPeriodCn(selectedHousehold.first_date ?? ''),
                end: formatPeriodCn(selectedHousehold.last_date ?? '')
              }) }}
            </p>
          </div>

          <div class="field-group form-span-2">
            <label class="field-label" for="predict-size">{{ t('predict.residents') }}</label>
            <div class="stepper">
              <button type="button" :aria-label="t('predict.decreasePopulation')" @click="store.changePopulation(-1)">−</button>
              <input
                id="predict-size"
                v-model.number="state.prediction.size"
                type="number"
                min="1"
                max="20"
                @blur="store.normalizePopulation()"
              >
              <span>{{ t('units.personSuffix') }}</span>
              <button type="button" :aria-label="t('predict.increasePopulation')" @click="store.changePopulation(1)">+</button>
            </div>
          </div>
        </div>

        <p class="form-help">
          {{ t('predict.help') }}
        </p>

        <button
          class="predict-submit"
          type="button"
          :disabled="state.prediction.loading"
          @click="store.runPrediction()"
        >
          <AppIcon
            :name="state.prediction.loading ? 'refresh' : 'arrowRight'"
            :size="13"
          />
          {{ state.prediction.loading ? t('predict.generating') : t('predict.generate') }}
        </button>

        <p v-if="modelSummary" class="predict-model-note">{{ modelSummary }}</p>
      </SpotlightCard>

      <SpotlightCard
        class="predict-result"
        role="region"
        spotlight-color="#9bf0ff"
      >
        <div class="result-top">
          <span class="result-label">
            <AppIcon name="bolt" :size="12" />
            {{ t('predict.nextDaily') }}
          </span>
          <span v-if="prediction" class="result-home-tag">
            {{ prediction.display_name }}
          </span>
        </div>
        <div class="result-main-value">
          {{
            nextMonth ? formatKwh(nextMonth.daily_average_energy_kwh) : '—'
          }}<small>{{ t('units.kwhPerDay') }}</small>
        </div>
        <div class="result-subline">
          <i></i>
          {{ nextMonth ? formatPeriodCn(nextMonth.period) : t('predict.waiting') }}
          · {{ t('predict.dataThrough', { date: anchorDate }) }}
        </div>
        <div class="result-divider"></div>

        <div
          v-if="months.length"
          class="result-months"
          role="group"
          :aria-label="t('predict.monthsAria')"
        >
          <button
            v-for="month in months"
            :key="month.period"
            class="result-month"
            :class="{ active: selectedMonthData?.period === month.period }"
            type="button"
            @click="store.selectPredictionMonth(month.period)"
          >
            <span class="result-month-head">
              <span class="result-month-period">{{ formatPeriodCn(month.period) }}</span>
              <span class="result-month-gap">
                {{ month.gap_months != null ? t('predict.gapPlus', { count: month.gap_months }) : t('predict.baseline') }}
              </span>
            </span>
            <strong class="result-month-value">
              {{ formatKwh(month.daily_average_energy_kwh) }}<small>{{ t('units.kwhPerDayShort') }}</small>
            </strong>
            <span class="result-month-meta">
              {{ formatNumber(Math.round(month.monthly_energy_estimate_kwh)) }} kWh ·
              {{ month.temperature_c.toFixed(1) }} °C
            </span>
            <span class="result-month-curve">
              {{ month.shape_basis === 'observed' ? t('predict.curveAvailable') : t('predict.noHourly') }}
            </span>
          </button>
        </div>
        <p v-else class="result-empty">{{ t('predict.empty') }}</p>

        <div class="result-divider"></div>
        <div class="result-facts">
          <div class="result-fact">
            <span>{{ t('predict.residentsLabel') }}</span>
            <strong>{{ prediction ? formatPeople(prediction.household_size) : '—' }}</strong>
          </div>
        </div>
        <p class="result-note">
          {{ t('predict.note', { location: prediction?.location ?? t('predict.locationDefault') }) }}
        </p>
      </SpotlightCard>
    </section>

    <DailyProfileChart
      v-if="selectedMonthData && selectedMonthData.average_daily_power_curve_kw.length"
      :period="selectedMonthData.period"
      :curve="selectedMonthData.average_daily_power_curve_kw"
      :loading="state.prediction.loading"
    />

    <SpotlightCard
      v-else-if="selectedMonthData"
      class="card predict-no-curve"
      role="region"
      spotlight-color="#0a84ff"
    >
      <span class="predict-no-curve-icon"><AppIcon name="info" :size="16" /></span>
      <div>
        <h2>{{ t('predict.noCurveTitle') }}</h2>
        <p>
          {{ t('predict.noCurveBefore') }}<code>refit_hourly_total.csv</code>{{ t('predict.noCurveAfter') }}
        </p>
      </div>
    </SpotlightCard>

    <ul v-if="visibleWarnings.length" class="predict-warnings">
      <li v-for="warning in visibleWarnings" :key="warning">
        <AppIcon name="info" :size="12" />
        <span>{{ warning }}</span>
      </li>
    </ul>

    <p v-if="prediction" class="predict-disclaimer">
      {{ t('predict.disclaimer', {
        segment: segmentLabel,
        count: prediction.history.length
      }) }}
    </p>
  </div>
</template>
