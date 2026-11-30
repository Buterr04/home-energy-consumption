<script setup lang="ts">
import type { EChartsOption } from 'echarts'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { echarts, type ChartInstance } from '../utils/echarts'
import { formatPeriodCn } from '../utils/format'

const props = withDefaults(
  defineProps<{
    period: string
    curve: number[]
    loading?: boolean
  }>(),
  { loading: false }
)

const chartEl = ref<HTMLElement | null>(null)
let chartInstance: ChartInstance | null = null
let resizeObserver: ResizeObserver | null = null

const values = computed(() => {
  const curve = props.curve ?? []
  return Array.from({ length: 24 }, (_, hour) =>
    Number.isFinite(Number(curve[hour])) ? Math.max(0, Number(curve[hour])) : 0
  )
})

const hours = computed(() => values.value.map((_, hour) => hour))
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
const periodLabel = computed(() => formatPeriodCn(props.period))

function formatProfileTooltip(params: unknown): string {
  const items = Array.isArray(params) ? params : [params]
  const index = (items[0] as { dataIndex?: number } | undefined)?.dataIndex ?? 0
  const value = values.value[index] ?? 0
  return `
    <div class="tooltip-date">${periodLabel.value} · ${index}:00</div>
    <div class="tooltip-row">
      <span class="tt-dot" style="--tt-color:#0a84ff"></span>
      <span>每小时平均功率</span>
      <strong>${value.toFixed(3)} kW</strong>
    </div>
  `
}

const chartOption = computed<EChartsOption>(() => ({
  animationDuration: 700,
  animationEasing: 'cubicOut',
  grid: { left: 46, right: 16, top: 30, bottom: 30 },
  tooltip: {
    trigger: 'axis',
    confine: true,
    backgroundColor: 'rgba(33, 43, 57, 0.92)',
    borderWidth: 0,
    padding: [9, 10],
    textStyle: { color: '#fff', fontSize: 12 },
    extraCssText:
      'border-radius:10px;box-shadow:0 12px 30px rgba(26,39,61,.22);backdrop-filter:blur(20px);',
    axisPointer: {
      type: 'line',
      lineStyle: {
        color: 'rgba(62, 89, 128, 0.28)',
        width: 1,
        type: [2, 3] as [number, number]
      },
      label: { show: false }
    },
    formatter: formatProfileTooltip
  },
  xAxis: {
    type: 'category',
    data: hours.value,
    boundaryGap: false,
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: {
      color: '#979fad',
      fontSize: 11.5,
      interval: (index: number) => index === 23 || index % 4 === 0,
      formatter: (value: string) => `${value}时`
    }
  },
  yAxis: {
    type: 'value',
    min: 0,
    max: yMax.value,
    splitNumber: 2,
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: {
      color: '#979fad',
      fontSize: 11.5,
      formatter: (value: number) => value.toFixed(2)
    },
    splitLine: {
      lineStyle: {
        color: 'rgba(65, 85, 112, 0.085)',
        type: [2, 5] as [number, number]
      }
    }
  },
  series: [
    {
      name: '每小时平均功率',
      type: 'line',
      data: values.value,
      showSymbol: true,
      symbol: 'circle',
      symbolSize: 4.4,
      lineStyle: {
        color: '#0a84ff',
        width: 2.1,
        shadowBlur: 8,
        shadowColor: 'rgba(10, 132, 255, 0.16)'
      },
      itemStyle: {
        color: '#fff',
        borderColor: '#0a84ff',
        borderWidth: 1.5
      },
      emphasis: {
        scale: 1.2,
        lineStyle: { width: 2.4 }
      },
      areaStyle: {
        color: {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 0,
          y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(10, 132, 255, 0.20)' },
            { offset: 1, color: 'rgba(10, 132, 255, 0)' }
          ]
        }
      },
      markPoint: {
        silent: true,
        symbol: 'circle',
        symbolSize: 8,
        itemStyle: {
          color: '#0a84ff',
          borderColor: '#fff',
          borderWidth: 2
        },
        label: {
          show: true,
          formatter: '峰值',
          position: 'top' as const,
          distance: 7,
          color: '#5c83b3',
          fontSize: 11,
          fontWeight: 600
        },
        data: [
          {
            name: '峰值',
            coord: [peakHour.value, peakValue.value] as [number, number]
          }
        ]
      }
    }
  ]
}))

function updateChart(): void {
  if (!chartInstance) return
  chartInstance.setOption(chartOption.value, { notMerge: true })
}

onMounted(() => {
  if (!chartEl.value) return
  chartInstance = echarts.init(chartEl.value)
  updateChart()
  resizeObserver = new ResizeObserver(() => chartInstance?.resize())
  resizeObserver.observe(chartEl.value)
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  chartInstance?.dispose()
  chartInstance = null
})

watch(chartOption, updateChart)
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

    <div class="profile-stage">
      <div
        ref="chartEl"
        class="echart-canvas profile-chart"
        role="img"
        :aria-label="`${periodLabel} 典型日 24 小时用电功率折线图`"
      ></div>
      <span class="chart-axis-unit profile-axis-unit">KW · 每小时平均</span>

      <div v-if="props.loading" class="chart-loading">
        <span class="spinner" aria-label="正在载入曲线"></span>
      </div>
    </div>
  </section>
</template>
