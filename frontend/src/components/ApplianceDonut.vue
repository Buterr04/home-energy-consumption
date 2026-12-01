<script setup lang="ts">
import type { EChartsOption } from 'echarts'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useEnergyStore } from '../stores/energy'
import { applianceMix } from '../utils/appliances'
import {
  formatCompact,
  formatKwh,
  formatPeriodCn
} from '../utils/format'
import { echarts, type ChartInstance } from '../utils/echarts'

const store = useEnergyStore()
const state = store.state
const mix = computed(() => applianceMix(state.breakdown))
const chartEl = ref<HTMLElement | null>(null)
let chartInstance: ChartInstance | null = null
let resizeObserver: ResizeObserver | null = null
const caption = computed(() => {
  let period = ''
  if (store.granularity() === 'month' || store.granularity() === 'year') {
    const range = store.rangeParams()
    period = `${formatPeriodCn(range.start)} — ${formatPeriodCn(range.end)}`
  } else {
    period = state.rangeMode === '7d' ? '近 7 天' : '近 30 天'
  }
  return `${period} · ${state.selectedIds.length} 户合计`
})

interface DonutSlice {
  name: string
  color: string
  value: number
  percent: number
}

const slices = computed<DonutSlice[]>(() => {
  const items = mix.value.items
  if (items.length <= 5) {
    return items.map((item) => ({
      name: item.name,
      color: item.color,
      value: item.kwh,
      percent: item.percent
    }))
  }

  const rest = items.slice(5)
  const restKwh = rest.reduce((sum, item) => sum + item.kwh, 0)
  return [
    ...items.slice(0, 5).map((item) => ({
      name: item.name,
      color: item.color,
      value: item.kwh,
      percent: item.percent
    })),
    {
      name: '其他',
      color: '#8e8e93',
      value: restKwh,
      percent: (restKwh / Math.max(mix.value.total, 0.001)) * 100
    }
  ]
})

function formatDonutTooltip(params: unknown): string {
  const items = Array.isArray(params) ? params : [params]
  const index = (items[0] as { dataIndex?: number } | undefined)?.dataIndex
  const item = index === undefined ? undefined : slices.value[index]
  if (!item) return ''
  return `
    <div class="tooltip-date">${item.name}</div>
    <div class="tooltip-row">
      <span class="tt-dot" style="--tt-color:${item.color}"></span>
      <span>用电量</span>
      <strong>${formatKwh(item.value)} kWh · ${item.percent.toFixed(1)}%</strong>
    </div>
  `
}

const chartOption = computed<EChartsOption>(() => ({
  animationDuration: 550,
  tooltip: {
    trigger: 'item',
    confine: true,
    backgroundColor: 'rgba(33, 43, 57, 0.92)',
    borderWidth: 0,
    padding: [9, 10],
    textStyle: { color: '#fff', fontSize: 12 },
    extraCssText:
      'border-radius:10px;box-shadow:0 12px 30px rgba(26,39,61,.22);backdrop-filter:blur(20px);',
    formatter: formatDonutTooltip
  },
  series: [
    {
      name: '电器构成',
      type: 'pie',
      silent: slices.value.length === 0,
      radius: ['64%', '97%'],
      center: ['50%', '50%'],
      startAngle: 90,
      avoidLabelOverlap: true,
      label: { show: false },
      labelLine: { show: false },
      itemStyle: {
        borderColor: 'rgba(252, 253, 255, 0.96)',
        borderWidth: 2,
        borderRadius: 3
      },
      emphasis: {
        scale: true,
        scaleSize: 3,
        itemStyle: {
          shadowBlur: 10,
          shadowColor: 'rgba(48, 71, 104, 0.12)'
        }
      },
      data: slices.value.length
        ? slices.value.map((item) => ({
            name: item.name,
            value: item.value,
            itemStyle: { color: item.color }
          }))
        : [
            {
              name: '无分项',
              value: 1,
              itemStyle: { color: 'rgba(142, 142, 147, 0.14)' }
            }
          ]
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
  <section class="card mix-card" aria-label="电器用电构成">
    <div class="compact-card-head">
      <h2>电器构成</h2>
      <span>{{ caption }}</span>
    </div>
    <div class="mix-body">
      <div
        class="donut"
      >
        <div
          ref="chartEl"
          class="echart-canvas donut-chart"
          role="img"
          :aria-label="
            '所选 ' +
            state.selectedIds.length +
            ' 户家庭的电器用电构成，共 ' +
            formatCompact(mix.total) +
            ' 千瓦时'
          "
        ></div>
        <div class="donut-center">
          <template v-if="mix.legend.length">
            <strong>{{ formatCompact(mix.total) }}</strong>
            <span>kWh</span>
          </template>
          <span v-else class="donut-empty">无分项</span>
        </div>
      </div>
      <div class="mix-legend">
        <div v-for="item in mix.legend" :key="item.name" class="mix-row">
          <span class="mix-color" :style="{ '--mix-color': item.color }"></span>
          <span class="mix-name">{{ item.name }}</span>
          <span class="mix-percent">{{ item.percent }}%</span>
        </div>
        <p v-if="!mix.legend.length" class="mix-empty">
          该数据源只记录整户总电量（Aggregate），没有分项电器读数。
        </p>
      </div>
    </div>
  </section>
</template>
