<script setup lang="ts">
import { computed, onMounted } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import DailyProfileChart from '../components/DailyProfileChart.vue'
import { useEnergyStore } from '../stores/energy'
import { formatKwh, formatNumber, formatPeriodCn } from '../utils/format'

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

const anchorLabel = computed(() => {
  const result = prediction.value
  if (!result?.last_reading_date) return '—'
  return `${formatPeriodCn(result.last_reading_date)} 起`
})

const segmentLabel = computed(() => {
  const result = prediction.value
  if (!result) return '—'
  return `${formatPeriodCn(result.anchor_month ?? '')} 之后`
})

// The API reports warnings in English; translate the ones the UI can show.
const WARNING_TEXT: Array<[string, string]> = [
  ['no hourly readings', '该数据源没有小时级读数，未生成 24 小时曲线。'],
  ['no history before this month', '该家庭在目标月之前没有历史记录，仅给出月度日均。'],
  ['Open-Meteo was unreachable', 'Open-Meteo 不可达，月平均温度改用本地参考数据。'],
  ['very few readings', '该家庭读数很少，预测结果可能不可靠。'],
]

function localizeWarning(warning: string): string {
  const match = WARNING_TEXT.find(([needle]) => warning.includes(needle))
  return match ? match[1] : warning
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
  return `模型 ${info.version}${mae != null ? ` · MAE ${Number(mae).toFixed(2)} kWh/日` : ''}`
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
      <div class="predict-form-card">
        <span class="form-kicker">
          <AppIcon name="sparkles" :size="10" />
          REFIT · 2-STAGE FORECAST
        </span>
        <h2>未来 3 个月用电预测</h2>
        <p>
          选择家庭后，模型从其最后一条用电记录之后连续预测 3 个月的日平均与月总用电量；
          若该数据源有小时级读数，同时给出下一个月典型日的 24 小时功率曲线。
        </p>

        <div class="form-grid">
          <div class="field-group form-span-2">
            <label class="field-label" for="predict-household">预测家庭</label>
            <div class="select-wrap">
              <select
                id="predict-household"
                :value="state.prediction.householdId ?? ''"
                @change="onHouseholdChange"
              >
                <option disabled value="">请选择家庭</option>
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
              {{ selectedHousehold.size_median ?? '—' }} 人 ·
              数据 {{ formatPeriodCn(selectedHousehold.first_date ?? '') }}
              至 {{ formatPeriodCn(selectedHousehold.last_date ?? '') }}
            </p>
          </div>

          <div class="field-group form-span-2">
            <label class="field-label" for="predict-size">居住人口</label>
            <div class="stepper">
              <button type="button" aria-label="减少人口" @click="store.changePopulation(-1)">−</button>
              <input
                id="predict-size"
                v-model.number="state.prediction.size"
                type="number"
                min="1"
                max="20"
                @blur="store.normalizePopulation()"
              >
              <span>人</span>
              <button type="button" aria-label="增加人口" @click="store.changePopulation(1)">+</button>
            </div>
          </div>
        </div>

        <p class="form-help">
          <strong>POST</strong> /api/v1/ai/predict · 仅需 household_id，可选 household_size。
          各月温度取 Loughborough 月平均温度（Open-Meteo）。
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
          {{ state.prediction.loading ? '模型推理中…' : '生成预测' }}
        </button>

        <p v-if="modelSummary" class="predict-model-note">{{ modelSummary }}</p>
      </div>

      <div class="predict-result">
        <div class="result-top">
          <span class="result-label">
            <AppIcon name="bolt" :size="12" />
            下个月预计日均用电
          </span>
          <span v-if="prediction" class="result-home-tag">
            {{ prediction.display_name }}
          </span>
        </div>
        <div class="result-main-value">
          {{
            nextMonth ? formatKwh(nextMonth.daily_average_energy_kwh) : '—'
          }}<small>kWh / 日</small>
        </div>
        <div class="result-subline">
          <i></i>
          {{ nextMonth ? formatPeriodCn(nextMonth.period) : '等待预测' }}
          · 数据截至 {{ anchorLabel }}
        </div>
        <div class="result-divider"></div>

        <div
          v-if="months.length"
          class="result-months"
          role="group"
          aria-label="未来三个月预测结果"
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
                {{ month.gap_months != null ? `+${month.gap_months} 月` : '基准' }}
              </span>
            </span>
            <strong class="result-month-value">
              {{ formatKwh(month.daily_average_energy_kwh) }}<small>kWh/日</small>
            </strong>
            <span class="result-month-meta">
              {{ formatNumber(Math.round(month.monthly_energy_estimate_kwh)) }} kWh ·
              {{ month.temperature_c.toFixed(1) }} °C
            </span>
            <span class="result-month-curve">
              {{ month.shape_basis === 'observed' ? '24h 曲线可用' : '无小时数据' }}
            </span>
          </button>
        </div>
        <p v-else class="result-empty">选择家庭后自动生成未来三个月的预测。</p>

        <div class="result-divider"></div>
        <div class="result-facts">
          <div class="result-fact">
            <span>居住人口</span>
            <strong>{{ prediction ? `${prediction.household_size} 人` : '—' }}</strong>
          </div>
        </div>
        <p class="result-note">
          日电量按 gap-aware 规则混合“最近观测”与历史 Ridge 模型，越远的月份观测权重越低；
          点击任一月可查看其 24 小时曲线。地点：{{ prediction?.location ?? 'Loughborough, UK' }}。
        </p>
      </div>
    </section>

    <DailyProfileChart
      v-if="selectedMonthData && selectedMonthData.average_daily_power_curve_kw.length"
      :period="selectedMonthData.period"
      :curve="selectedMonthData.average_daily_power_curve_kw"
      :loading="state.prediction.loading"
    />

    <section v-else-if="selectedMonthData" class="card predict-no-curve">
      <span class="predict-no-curve-icon"><AppIcon name="info" :size="16" /></span>
      <div>
        <h2>该数据源没有小时级读数</h2>
        <p>
          当前只预测月度日均与月总用电量，不生成 24 小时功率曲线。
          导入包含小时级读数（如 <code>refit_hourly_total.csv</code>）的数据源后即可查看曲线。
        </p>
      </div>
    </section>

    <ul v-if="visibleWarnings.length" class="predict-warnings">
      <li v-for="warning in visibleWarnings" :key="warning">
        <AppIcon name="info" :size="12" />
        <span>{{ warning }}</span>
      </li>
    </ul>

    <p v-if="prediction" class="predict-disclaimer">
      {{ segmentLabel }}的预测基于该家庭的历史月度记录（界面展示最近
      {{ prediction.history.length }} 个月）；预测越远，观测权重越低，越依赖历史 Ridge 与季节形状。
    </p>
  </div>
</template>
