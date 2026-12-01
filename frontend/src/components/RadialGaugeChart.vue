<script setup lang="ts">
import type { EChartsOption } from 'echarts'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import { echarts, type ChartInstance } from '../utils/echarts'

const props = withDefaults(
  defineProps<{
    value: number
    color: string
    trackColor: string
    thickness?: number
    glow?: boolean
    label?: string
  }>(),
  {
    thickness: 6,
    glow: false,
    label: ''
  }
)

const chartEl = ref<HTMLElement | null>(null)
let chartInstance: ChartInstance | null = null
let resizeObserver: ResizeObserver | null = null

const chartOption = computed<EChartsOption>(() => {
  const value = Math.min(100, Math.max(0, Number(props.value) || 0))
  return {
    animationDuration: 650,
    animationEasing: 'cubicOut',
    series: [
      {
        type: 'gauge',
        startAngle: 90,
        endAngle: -270,
        min: 0,
        max: 100,
        radius: '92%',
        center: ['50%', '50%'],
        silent: true,
        pointer: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
        anchor: { show: false },
        title: { show: false },
        detail: { show: false },
        progress: {
          show: true,
          width: props.thickness,
          roundCap: true,
          itemStyle: {
            color: props.color,
            shadowBlur: props.glow ? 6 : 0,
            shadowColor: props.color
          }
        },
        axisLine: {
          lineStyle: {
            width: props.thickness,
            color: [[1, props.trackColor]]
          }
        },
        data: [{ value }]
      }
    ]
  }
})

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
    class="radial-gauge-chart"
    role="img"
    :aria-label="`${props.label || t('chart.progressLabel')} ${Math.round(props.value)}%`"
  ></div>
</template>
