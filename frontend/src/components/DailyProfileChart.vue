<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { formatPeriodCn } from '../utils/format'

const props = withDefaults(
  defineProps<{
    period: string
    curve: number[]
    loading?: boolean
  }>(),
  { loading: false }
)

// The chart is drawn in real CSS pixels (viewBox tracks the measured width) so
// the axis labels keep the same size as the rest of the UI.
const stage = ref<HTMLElement | null>(null)
const chartWidth = ref(860)
let resizeObserver: ResizeObserver | null = null

const PAD = { top: 22, right: 16, bottom: 30, left: 46 }

const width = computed(() => chartWidth.value)
const height = computed(() =>
  Math.min(300, Math.max(190, Math.round(chartWidth.value * 0.24)))
)
const plotWidth = computed(() => Math.max(120, width.value - PAD.left - PAD.right))
const plotHeight = computed(() => Math.max(80, height.value - PAD.top - PAD.bottom))
const baseline = computed(() => PAD.top + plotHeight.value)

const values = computed(() => {
  const curve = props.curve ?? []
  return Array.from({ length: 24 }, (_, hour) =>
    Number.isFinite(Number(curve[hour])) ? Math.max(0, Number(curve[hour])) : 0
  )
})

const peakValue = computed(() => Math.max(...values.value, 0))
const peakHour = computed(() => {
  const list = values.value
  let best = 0
  for (let hour = 1; hour < list.length; hour += 1) {
    if (list[hour] > list[best]) best = hour
  }
  return best
})
const yMax = computed(() => Math.max(peakValue.value * 1.15, 0.1))
const dailyTotal = computed(() =>
  values.value.reduce((sum, value) => sum + value, 0)
)

function xAt(hour: number): number {
  return PAD.left + (plotWidth.value * hour) / 23
}

function yAt(value: number): number {
  return baseline.value - (value / yMax.value) * plotHeight.value
}

const points = computed(() =>
  values.value.map((value, hour) => ({
    hour,
    value,
    x: xAt(hour),
    y: yAt(value)
  }))
)

const linePath = computed(() =>
  points.value
    .map(
      (point, index) =>
        `${index === 0 ? 'M' : 'L'} ${point.x.toFixed(2)} ${point.y.toFixed(2)}`
    )
    .join(' ')
)

const areaPath = computed(() => {
  const first = points.value[0]
  const last = points.value[points.value.length - 1]
  if (!first || !last) return ''
  return (
    `M ${first.x.toFixed(2)} ${baseline.value} ` +
    points.value
      .map((point) => `L ${point.x.toFixed(2)} ${point.y.toFixed(2)}`)
      .join(' ') +
    ` L ${last.x.toFixed(2)} ${baseline.value} Z`
  )
})

const yTicks = computed(() =>
  [0, 0.5, 1].map((ratio) => ({
    y: baseline.value - plotHeight.value * ratio,
    label: (yMax.value * ratio).toFixed(2)
  }))
)

const xTicks = computed(() =>
  [0, 4, 8, 12, 16, 20, 23].map((hour) => ({
    hour,
    x: xAt(hour),
    label: `${hour}时`
  }))
)

const peakPoint = computed(() => points.value[peakHour.value])
const periodLabel = computed(() => formatPeriodCn(props.period))

onMounted(() => {
  if (!stage.value) return
  resizeObserver = new ResizeObserver((entries) => {
    const rect = entries[0]?.contentRect
    if (!rect) return
    chartWidth.value = Math.max(320, Math.round(rect.width))
  })
  resizeObserver.observe(stage.value)
})

onBeforeUnmount(() => resizeObserver?.disconnect())
</script>

<template>
  <section class="card profile-card">
    <header class="card-heading">
      <div>
        <h2>典型日 24 小时功率曲线</h2>
        <p>
          {{ periodLabel }} · 每小时平均功率
          · 峰值 {{ peakValue.toFixed(3) }} kW（{{ peakHour }} 时）
        </p>
      </div>
      <span class="profile-total">
        <small>日合计</small>
        {{ dailyTotal.toFixed(2) }} kWh
      </span>
    </header>

    <div ref="stage" class="profile-stage">
      <svg
        class="profile-svg"
        :viewBox="`0 0 ${width} ${height}`"
        :width="width"
        :height="height"
        role="img"
        :aria-label="`${periodLabel} 典型日 24 小时用电功率折线图`"
      >
        <defs>
          <linearGradient id="profileArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#0a84ff" stop-opacity="0.2" />
            <stop offset="100%" stop-color="#0a84ff" stop-opacity="0" />
          </linearGradient>
        </defs>

        <g v-for="tick in yTicks" :key="'y-' + tick.label">
          <line
            class="grid-line"
            :x1="PAD.left"
            :x2="width - PAD.right"
            :y1="tick.y"
            :y2="tick.y"
          />
          <text
            class="axis-label"
            :x="PAD.left - 9"
            :y="tick.y + 4"
            text-anchor="end"
          >{{ tick.label }}</text>
        </g>

        <text class="axis-unit" :x="PAD.left" y="13">KW · 每小时平均</text>

        <path class="profile-area" :d="areaPath" fill="url(#profileArea)" />
        <path class="profile-line" :d="linePath" />

        <g v-for="point in points" :key="'pt-' + point.hour">
          <circle
            class="profile-dot"
            :class="{ peak: point.hour === peakHour }"
            :cx="point.x"
            :cy="point.y"
            :r="point.hour === peakHour ? 3.6 : 2.2"
          >
            <title>{{ point.hour }}:00 · {{ point.value.toFixed(3) }} kW</title>
          </circle>
        </g>

        <text
          v-if="peakPoint"
          class="profile-peak-label"
          :x="peakPoint.x"
          :y="Math.max(12, peakPoint.y - 10)"
          text-anchor="middle"
        >峰值</text>

        <g v-for="tick in xTicks" :key="'x-' + tick.hour">
          <text
            class="axis-label"
            :x="tick.x"
            :y="height - 9"
            text-anchor="middle"
          >{{ tick.label }}</text>
        </g>
      </svg>

      <div v-if="props.loading" class="chart-loading">
        <span class="spinner" aria-label="正在载入曲线"></span>
      </div>
    </div>
  </section>
</template>
