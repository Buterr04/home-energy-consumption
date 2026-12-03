<script setup lang="ts">
import type { EChartsOption } from 'echarts'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import { FILTER_OPTIONS, useEnergyStore, type FilterMode } from '../stores/energy'
import { buildChart } from '../utils/chart'
import {
  axisValue,
  formatKwh,
  formatPeriodCn,
  formatPeriodShort
} from '../utils/format'
import { echarts, type ChartInstance } from '../utils/echarts'
import AppIcon from './AppIcon.vue'
import SpotlightCard from './SpotlightCard.vue'

const props = withDefaults(
  defineProps<{
    title?: string
    analysis?: boolean
  }>(),
  {
    title: '',
    analysis: false
  }
)

const store = useEnergyStore()
const state = store.state
const filterOpen = ref(false)
const filterWrap = ref<HTMLElement | null>(null)
const chartEl = ref<HTMLElement | null>(null)
let chartInstance: ChartInstance | null = null
let resizeObserver: ResizeObserver | null = null

const chart = computed(() =>
  buildChart(state.seriesData, state.averageData, store.granularity())
)

const chartWindowLabel = computed(() => {
  const periods = chart.value.periods
  if (!periods.length) return t('trend.noData')
  if (store.granularity() === 'month') {
    return `${formatPeriodCn(periods[0])} — ${formatPeriodCn(periods[periods.length - 1])}`
  }
  return `${formatPeriodCn(periods[0])} — ${formatPeriodCn(periods[periods.length - 1])}`
})

const chartSubtitle = computed(() =>
  store.granularity() === 'year'
    ? t('trend.subtitleYearly')
    : store.granularity() === 'month'
      ? t('trend.subtitleMonthly')
      : t('trend.subtitleDaily')
)

function escapeHtml(value: string): string {
  return value.replace(
    /[&<>"']/g,
    (character) =>
      ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
      })[character] ?? character
  )
}

function formatTrendTooltip(params: unknown): string {
  const data = chart.value
  const items = Array.isArray(params) ? params : [params]
  const index = (items[0] as { dataIndex?: number } | undefined)?.dataIndex
  if (index === undefined || !data.periods[index]) return ''

  const rows = data.series
    .map((series) => {
      const value = series.values[index]
      return `
        <div class="tooltip-row">
          <span class="tt-dot" style="--tt-color:${series.color}"></span>
          <span>${escapeHtml(series.display_name)}</span>
          <strong>${value === null ? '—' : formatKwh(value)}</strong>
        </div>
      `
    })
    .join('')
  const averageRow = state.showAverage
    ? `
      <div class="tooltip-row average">
        <span class="tt-dot"></span>
        <span>${t('trend.allHomesAverage')}</span>
        <strong>${formatKwh(data.avgValues[index])}</strong>
      </div>
    `
    : ''

  return `
    <div class="tooltip-date">${formatPeriodCn(data.periods[index])}</div>
    ${rows}${averageRow}
  `
}

const chartOption = computed<EChartsOption>(() => {
  const data = chart.value
  const peakMarker = data.peakPoint
    ? {
        markLine: {
          silent: true,
          symbol: 'none',
          label: { show: false },
          lineStyle: {
            color: 'rgba(10, 132, 255, 0.18)',
            width: 1,
            type: [2, 4] as [number, number]
          },
          data: [{ xAxis: data.peakPoint.period }]
        },
        markPoint: {
          silent: true,
          symbol: 'circle',
          symbolSize: 5.6,
          itemStyle: {
            color: '#fff',
            borderColor: '#0a84ff',
            borderWidth: 1.5
          },
          label: {
            show: true,
            formatter: t('trend.peak'),
            position: 'top' as const,
            distance: 6,
            color: '#5684b6',
            fontSize: 11,
            fontWeight: 600
          },
          data: [
            {
              name: t('trend.peak'),
              coord: [data.peakPoint.period, data.peakPoint.value] as [
                string,
                number
              ]
            }
          ]
        }
      }
    : {}
  const averageSeries = state.showAverage
    ? [
        {
          name: t('trend.allHomesAverage'),
          type: 'line' as const,
          data: data.avgValues,
          connectNulls: true,
          showSymbol: false,
          z: 1,
          ...(data.series.length ? {} : peakMarker),
          lineStyle: {
            color: 'rgba(108, 121, 140, 0.72)',
            width: 1.4,
            type: [4, 5] as [number, number]
          },
          itemStyle: { color: '#6c7990' },
          areaStyle: {
            color: {
              type: 'linear' as const,
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: 'rgba(108, 130, 159, 0.12)' },
                { offset: 1, color: 'rgba(108, 130, 159, 0)' }
              ]
            }
          }
        }
      ]
    : []

  const householdSeries = data.series.map((series, index) => {
    const lastPoint = series.lastPoint
    return {
      name: series.display_name,
      type: 'line' as const,
      data: series.values,
      connectNulls: true,
      showSymbol: false,
      symbol: 'circle',
      z: 3,
      ...(index === 0 ? peakMarker : {}),
      lineStyle: {
        color: series.color,
        width: 2.2
      },
      itemStyle: { color: series.color },
      emphasis: {
        focus: 'series' as const,
        lineStyle: { width: 2.8 }
      },
      markPoint: lastPoint
        ? {
            silent: true,
            symbol: 'circle',
            symbolSize: 6.4,
            itemStyle: {
              color: series.color,
              borderColor: 'rgba(255, 255, 255, 0.94)',
              borderWidth: 2
            },
            label: { show: false },
            data: [
              {
                name: series.display_name,
                coord: [data.periods[lastPoint.index], lastPoint.value] as [
                  string,
                  number
                ]
              }
            ]
          }
        : undefined
    }
  })

  return {
    animationDuration: 900,
    animationEasing: 'cubicOut',
    grid: { left: 44, right: 16, top: 30, bottom: 34 },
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
      formatter: formatTrendTooltip
    },
    xAxis: {
      type: 'category',
      data: data.periods,
      boundaryGap: false,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: '#979fad',
        fontSize: 11.5,
        hideOverlap: true,
        formatter: (value: string) => formatPeriodShort(value)
      }
    },
    yAxis: {
      type: 'value',
      min: data.yMin,
      max: data.yMax,
      splitNumber: 3,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: '#979fad',
        fontSize: 11.5,
        formatter: (value: number) => axisValue(value)
      },
      splitLine: {
        lineStyle: {
          color: 'rgba(65, 85, 112, 0.085)',
          type: [2, 5] as [number, number]
        }
      }
    },
    series: [...averageSeries, ...householdSeries]
  }
})

function updateChart(): void {
  if (!chartInstance) return
  chartInstance.setOption(chartOption.value, { notMerge: true })
}

async function selectFilter(mode: FilterMode): Promise<void> {
  filterOpen.value = false
  await store.setFilter(mode)
}

function handleDocumentClick(event: MouseEvent): void {
  if (filterWrap.value && !filterWrap.value.contains(event.target as Node)) {
    filterOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', handleDocumentClick)
  if (!chartEl.value) return
  chartInstance = echarts.init(chartEl.value)
  updateChart()
  resizeObserver = new ResizeObserver(() => chartInstance?.resize())
  resizeObserver.observe(chartEl.value)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', handleDocumentClick)
  resizeObserver?.disconnect()
  chartInstance?.dispose()
  chartInstance = null
})

watch(chartOption, updateChart)
</script>

<template>
  <SpotlightCard
    class="card trend-card"
    role="region"
    spotlight-color="#0a84ff"
    :aria-label="t('trend.aria')"
  >
    <header class="card-heading">
      <div>
        <h2>{{ props.title || t('trend.title') }}</h2>
        <p>
          {{ chartWindowLabel }} · {{ chartSubtitle }}
          · {{ t('trend.missingConnected') }}
          <template v-if="props.analysis"> · {{ t('trend.maxFive') }}</template>
        </p>
      </div>
      <div class="chart-actions">
        <label class="switch-control">
          <input
            :checked="state.showAverage"
            type="checkbox"
            @change="store.setShowAverage(($event.target as HTMLInputElement).checked)"
          >
          <span class="switch-track"></span>
          <span>{{ t('trend.showAverage') }}</span>
        </label>
        <div ref="filterWrap" class="filter-wrap">
          <button
            class="filter-button"
            :class="{ open: filterOpen }"
            type="button"
            @click.stop="filterOpen = !filterOpen"
          >
            <AppIcon name="sliders" :size="12" />
            {{ store.filterLabel() }}
            <span class="chevron"><AppIcon name="chevronDown" :size="10" /></span>
          </button>
          <div v-if="filterOpen" class="filter-menu">
            <button
              v-for="option in FILTER_OPTIONS"
              :key="option.id"
              class="filter-option"
              :class="{ active: state.filterMode === option.id }"
              :disabled="!store.filterAvailable(option.id)"
              :title="store.filterAvailable(option.id) ? undefined : t('filter.unavailableTooltip')"
              type="button"
              @click.stop="selectFilter(option.id)"
            >
              <span>{{ option.label }}</span>
              <span class="option-check"><AppIcon name="check" :size="10" /></span>
            </button>
          </div>
        </div>
      </div>
    </header>

    <div class="chart-legend">
      <span v-for="series in chart.series" :key="series.household_id" class="legend-item">
        <span class="legend-dot" :style="{ '--legend-color': series.color }"></span>
        {{ series.display_name }}
      </span>
      <span v-if="state.showAverage" class="legend-item">
        <span class="legend-line"></span>
        {{ t('trend.allHomesAverage') }}
      </span>
    </div>

    <div class="chart-stage">
      <div
        ref="chartEl"
        class="echart-canvas"
        role="img"
        :aria-label="t('trend.chartAria')"
      ></div>
      <span class="chart-axis-unit">{{ chart.axisUnit }}</span>
      <div v-if="state.loading" class="chart-loading">
        <span class="spinner" :aria-label="t('trend.loadingAria')"></span>
      </div>
    </div>
  </SpotlightCard>
</template>
