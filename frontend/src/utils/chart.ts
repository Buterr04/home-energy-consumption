import type { AverageSeriesPoint, Granularity, HouseholdSeries } from '../api/types'
import { PALETTE } from '../data/constants'

export interface ChartLastPoint {
  index: number
  value: number
}

export interface ChartSeries {
  household_id: number
  display_name: string
  color: string
  values: Array<number | null>
  lastPoint: ChartLastPoint | null
}

export interface ChartPeakPoint {
  period: string
  value: number
}

export interface ChartData {
  periods: string[]
  avgValues: Array<number | null>
  series: ChartSeries[]
  peakPoint: ChartPeakPoint | null
  axisUnit: string
  yMin: number
  yMax: number
}

export function buildChart(
  seriesData: HouseholdSeries[],
  averageData: AverageSeriesPoint[],
  granularity: Granularity
): ChartData {
  const periodSet = new Set<string>()
  seriesData.forEach((series) => series.points.forEach((point) => periodSet.add(point.period)))
  averageData.forEach((point) => periodSet.add(point.period))
  const periods = Array.from(periodSet).sort()

  if (!periods.length) {
    return {
      periods,
      avgValues: [],
      series: [],
      peakPoint: null,
      axisUnit:
        granularity === 'year'
          ? 'KWH / YEAR'
          : granularity === 'month'
            ? 'KWH / MONTH'
            : 'KWH / DAY',
      yMin: 0,
      yMax: 1
    }
  }

  const avgMap = new Map(averageData.map((point) => [point.period, point.avg_kwh]))
  const rawSeries = seriesData.map((series, index) => {
    const pointMap = new Map(series.points.map((point) => [point.period, point.kwh]))
    return {
      ...series,
      color: PALETTE[(series.color_index == null ? index : series.color_index) % PALETTE.length],
      values: periods.map((period) => {
        const value = pointMap.get(period)
        return value === null || value === undefined || !Number.isFinite(value) ? null : value
      })
    }
  })
  const avgValues = periods.map((period, index) => {
    if (avgMap.has(period)) return avgMap.get(period) ?? null
    const values = rawSeries
      .map((series) => series.values[index])
      .filter((value): value is number => value !== null && Number.isFinite(value))
    return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null
  })
  const allValues = rawSeries
    .flatMap((series) => series.values)
    .concat(avgValues)
    .filter((value): value is number => value !== null && Number.isFinite(value))
  const rawMin = allValues.length ? Math.min(...allValues) : 0
  const rawMax = allValues.length ? Math.max(...allValues) : 1
  const span = Math.max(
    rawMax - rawMin,
    granularity === 'year' ? 40 : granularity === 'month' ? 8 : 0.6
  )
  const yMin = Number(Math.max(0, rawMin - span * 0.18).toFixed(1))
  const yMax = Number((rawMax + span * 0.22).toFixed(1))

  const series = rawSeries.map((item) => {
    let lastPoint: ChartLastPoint | null = null
    item.values.forEach((value, index) => {
      if (value !== null && Number.isFinite(value)) {
        lastPoint = { index, value }
      }
    })
    return {
      household_id: item.household_id,
      display_name: item.display_name,
      color: item.color,
      values: item.values,
      lastPoint
    }
  })

  const maxIndex = avgValues.reduce<number>((best, value, index) => {
    if (value === null) return best
    if (best === -1) return index
    return value > (avgValues[best] ?? -Infinity) ? index : best
  }, -1)
  const peakPoint =
    maxIndex >= 0
      ? {
          period: periods[maxIndex],
          value: avgValues[maxIndex] ?? 0
        }
      : null

  return {
    periods,
    avgValues,
    series,
    peakPoint,
    axisUnit:
      granularity === 'year'
        ? 'KWH / YEAR'
        : granularity === 'month'
          ? 'KWH / MONTH'
          : 'KWH / DAY',
    yMin,
    yMax
  }
}
