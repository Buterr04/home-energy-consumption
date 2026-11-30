<script setup lang="ts">
import type { EChartsOption } from 'echarts'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { echarts, type ChartInstance } from '../utils/echarts'

const props = defineProps<{
  values: number[]
  color: string
}>()

const chartEl = ref<HTMLElement | null>(null)
let chartInstance: ChartInstance | null = null
let resizeObserver: ResizeObserver | null = null

const chartOption = computed<EChartsOption>(() => ({
  animationDuration: 450,
  grid: { left: 1, right: 1, top: 2, bottom: 2 },
  xAxis: {
    type: 'category',
    show: false,
    boundaryGap: false,
    data: props.values.map((_, index) => index)
  },
  yAxis: {
    type: 'value',
    show: false,
    scale: true,
    min: 'dataMin',
    max: 'dataMax'
  },
  series: [
    {
      type: 'line',
      data: props.values,
      showSymbol: false,
      silent: true,
      lineStyle: {
        color: props.color,
        width: 1.8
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
  <div
    ref="chartEl"
    class="sparkline-chart"
    aria-hidden="true"
  ></div>
</template>
