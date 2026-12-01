import { computed, reactive, watch } from 'vue'
import {
  api,
  ApiError,
  getAccessToken,
  getApiBase,
  getDataSourceId,
  setAccessToken,
  setApiBase,
  setDataSourceId
} from '../api/client'
import type {
  Appliance,
  AverageSeriesPoint,
  AuthUser,
  BreakdownItem,
  DataSourceInfo,
  Granularity,
  Household,
  HouseholdSeries,
  ModelInfo,
  PredictResponse,
  RangeOption
} from '../api/types'
import { PALETTE } from '../data/constants'
import { t } from '../i18n'
import {
  addDays,
  downloadBlob,
  formatPeriodCn,
  isoDate,
  periodYear
} from '../utils/format'

export type RangeMode = '7d' | '30d' | '12m' | '5y'
export type FilterMode = 'all' | 'exclude-fridge' | 'exclude-heater' | 'exclude-other'
export type AuthStatus = 'connecting' | 'authenticated' | 'anonymous' | 'offline'

export interface RangeParams {
  start: string
  end: string
  granularity: Granularity
  periodLabel: string
}

interface ToastState {
  visible: boolean
  message: string
  tone: 'default' | 'warn'
}

export interface PredictionState {
  householdId: number | null
  size: number
  lastPrediction: PredictResponse | null
  selectedMonth: string | null
  loading: boolean
}

export interface RecentReport {
  name: string
  time: string
  size: string
}

interface EnergyState {
  authStatus: AuthStatus
  rangeMode: RangeMode
  filterMode: FilterMode
  showAverage: boolean
  connected: boolean
  apiBusy: boolean
  apiError: string
  apiBase: string
  user: AuthUser | null
  dataSources: DataSourceInfo[]
  dataSourceId: string
  dataSourceName: string
  households: Household[]
  appliances: Appliance[]
  selectedIds: number[]
  seriesData: HouseholdSeries[]
  averageData: AverageSeriesPoint[]
  breakdown: BreakdownItem[]
  modelInfo: ModelInfo
  loading: boolean
  prediction: PredictionState
  recentReports: RecentReport[]
  toast: ToastState
}

const FILTER_LABEL_KEYS: Record<FilterMode, string> = {
  all: 'filter.all',
  'exclude-fridge': 'filter.excludeFridge',
  'exclude-heater': 'filter.excludeHeater',
  'exclude-other': 'filter.excludeOther'
}

export const RANGE_OPTIONS = computed<RangeOption[]>(() => [
  { id: '7d', label: t('range.7d') },
  { id: '30d', label: t('range.30d') },
  { id: '12m', label: t('range.12m') },
  { id: '5y', label: t('range.5y') }
])

export const FILTER_OPTIONS = computed<Array<{ id: FilterMode; label: string }>>(() => [
  { id: 'all', label: t(FILTER_LABEL_KEYS.all) },
  { id: 'exclude-fridge', label: t(FILTER_LABEL_KEYS['exclude-fridge']) },
  { id: 'exclude-heater', label: t(FILTER_LABEL_KEYS['exclude-heater']) },
  { id: 'exclude-other', label: t(FILTER_LABEL_KEYS['exclude-other']) }
])

const EMPTY_MODEL: ModelInfo = {
  version: '',
  trained_at: null,
  target: 'avg_daily_kwh',
  input_fields: ['last_reading_date', 'household_size', 'monthly_temperature_c'],
  features: [],
  metrics: { mae: null, rmse: null, r2: null },
  training_rows: 0,
  validation_rows: 0
}

export const energy = reactive<EnergyState>({
  authStatus: 'connecting',
  rangeMode: '30d',
  filterMode: 'all',
  showAverage: true,
  connected: false,
  apiBusy: false,
  apiError: '',
  apiBase: getApiBase(),
  user: null,
  dataSources: [],
  dataSourceId: getDataSourceId(),
  dataSourceName: '',
  households: [],
  appliances: [],
  selectedIds: [],
  seriesData: [],
  averageData: [],
  breakdown: [],
  modelInfo: { ...EMPTY_MODEL, metrics: { ...EMPTY_MODEL.metrics } },
  loading: false,
  prediction: {
    householdId: null,
    size: 1,
    lastPrediction: null,
    selectedMonth: null,
    loading: false
  },
  recentReports: [],
  toast: { visible: false, message: '', tone: 'default' }
})

let toastTimer: number | undefined
let requestSeq = 0

function selectedHouseholds(): Household[] {
  return energy.selectedIds
    .map((id) => energy.households.find((home) => home.household_id === id))
    .filter((home): home is Household => Boolean(home))
}

function activeEndDate(): string {
  const dates = selectedHouseholds()
    .map((home) => home.last_date)
    .filter((date): date is string => Boolean(date))
    .sort()
  return dates.length ? dates[0] : isoDate(new Date())
}

function granularity(): Granularity {
  if (energy.rangeMode === '12m') return 'month'
  if (energy.rangeMode === '5y') return 'year'
  return 'day'
}

function filterLabel(): string {
  return t(FILTER_LABEL_KEYS[energy.filterMode])
}

function applianceIdForFilter(mode: FilterMode): number | null {
  const wanted =
    mode === 'exclude-fridge'
      ? 'fridge'
      : mode === 'exclude-heater'
        ? 'heater'
        : mode === 'exclude-other'
          ? 'other'
          : ''
  if (!wanted) return null
  return (
    energy.appliances.find(
      (appliance) => appliance.name.trim().toLowerCase() === wanted
    )?.appliance_id ?? null
  )
}

function excludedApplianceId(): number | null {
  return applianceIdForFilter(energy.filterMode)
}

function filterAvailable(mode: FilterMode): boolean {
  return mode === 'all' || applianceIdForFilter(mode) !== null
}

function normalizeFilterMode(): void {
  if (!filterAvailable(energy.filterMode)) energy.filterMode = 'all'
}

function rangeParams(): RangeParams {
  const end = activeEndDate()
  let start = end
  if (energy.rangeMode === '7d') {
    const date = new Date(`${end}T00:00:00Z`)
    date.setUTCDate(date.getUTCDate() - 6)
    start = isoDate(date)
  } else if (energy.rangeMode === '30d') {
    const date = new Date(`${end}T00:00:00Z`)
    date.setUTCDate(date.getUTCDate() - 29)
    start = isoDate(date)
  } else if (energy.rangeMode === '12m') {
    const endYear = Number(periodYear(end))
    const endMonth = Number(end.slice(5, 7))
    const startIndex = endYear * 12 + endMonth - 12
    const startYear = Math.floor(startIndex / 12)
    const startMonth = (startIndex % 12) + 1
    start = `${startYear}-${String(startMonth).padStart(2, '0')}-01`
  } else {
    start = `${Number(periodYear(end)) - 4}-01-01`
  }
  return {
    start,
    end,
    granularity: granularity(),
    periodLabel: formatPeriodCn(end)
  }
}

function expectedPeriods(start: string, end: string, unit: Granularity): string[] {
  const periods: string[] = []
  if (unit === 'day') {
    let cursor = start
    while (cursor <= end) {
      periods.push(cursor)
      cursor = addDays(cursor, 1)
    }
    return periods
  }
  if (unit === 'month') {
    let year = Number(start.slice(0, 4))
    let month = Number(start.slice(5, 7))
    const endYear = Number(end.slice(0, 4))
    const endMonth = Number(end.slice(5, 7))
    while (year < endYear || (year === endYear && month <= endMonth)) {
      periods.push(`${year}-${String(month).padStart(2, '0')}`)
      month += 1
      if (month > 12) {
        month = 1
        year += 1
      }
    }
    return periods
  }
  for (let year = Number(start.slice(0, 4)); year <= Number(end.slice(0, 4)); year += 1) {
    periods.push(String(year))
  }
  return periods
}

function buildQueryParams(): URLSearchParams {
  const range = rangeParams()
  const params = new URLSearchParams()
  energy.selectedIds.forEach((id) => params.append('household_ids', String(id)))
  params.set('granularity', range.granularity)
  params.set('start_date', range.start)
  params.set('end_date', range.end)
  const excluded = excludedApplianceId()
  if (excluded) params.append('exclude_appliance_ids', String(excluded))
  return params
}

function colorForHousehold(id: number): string {
  const selectedIndex = energy.selectedIds.indexOf(id)
  if (selectedIndex >= 0) return PALETTE[selectedIndex % PALETTE.length]
  const originalIndex = energy.households.findIndex((home) => home.household_id === id)
  return PALETTE[Math.max(0, originalIndex) % PALETTE.length]
}

function resetPredictionOutput(): void {
  energy.prediction.lastPrediction = null
  energy.prediction.selectedMonth = null
}

function clearData(): void {
  requestSeq += 1
  energy.user = null
  energy.dataSourceName = ''
  energy.households = []
  energy.appliances = []
  energy.selectedIds = []
  energy.seriesData = []
  energy.averageData = []
  energy.breakdown = []
  energy.modelInfo = { ...EMPTY_MODEL, metrics: { ...EMPTY_MODEL.metrics } }
  energy.loading = false
  energy.prediction.size = 1
  energy.prediction.lastPrediction = null
  energy.prediction.selectedMonth = null
  energy.prediction.householdId = null
  energy.recentReports = []
  energy.connected = false
}

async function loadLiveData(): Promise<void> {
  if (!energy.connected || !getAccessToken()) return
  if (!energy.selectedIds.length) {
    energy.seriesData = []
    energy.averageData = []
    energy.breakdown = []
    return
  }
  const sequence = ++requestSeq
  energy.loading = true
  try {
    const range = rangeParams()
    const seriesParams = buildQueryParams()
    const averageParams = new URLSearchParams(seriesParams)
    averageParams.delete('household_ids')
    averageParams.set('scope', 'all')
    const breakdownParams = new URLSearchParams()
    energy.selectedIds.forEach((id) =>
      breakdownParams.append('household_ids', String(id))
    )
    breakdownParams.set('start_date', range.start)
    breakdownParams.set('end_date', range.end)
    const [seriesResponse, averageResponse, breakdownResponse] = await Promise.all([
      api.series(seriesParams),
      api.average(averageParams),
      api.breakdown(breakdownParams)
    ])
    if (sequence !== requestSeq) return

    const allPeriods = expectedPeriods(
      range.start,
      range.end,
      range.granularity
    )
    energy.seriesData = energy.selectedIds.map((id, index) => {
      const rows = seriesResponse.items.filter((item) => item.household_id === id)
      const rowMap = new Map(rows.map((row) => [row.period, row]))
      return {
        household_id: id,
        display_name:
          rows[0]?.display_name ||
          energy.households.find((home) => home.household_id === id)?.display_name ||
          `Home ${id}`,
        color_index: rows[0]?.color_index ?? index,
        points: allPeriods.map((period) => {
          const row = rowMap.get(period)
          return { period, kwh: row?.kwh ?? null }
        })
      }
    })
    energy.averageData = averageResponse.items.map((item) => ({
      period: item.period,
      avg_kwh: item.avg_kwh
    }))
    energy.breakdown = breakdownResponse.items
  } catch (error) {
    if (sequence !== requestSeq) return
    if (error instanceof ApiError && error.status === 401) {
      handleSessionExpired()
      return
    }
    notify(error instanceof Error ? error.message : t('toast.loadFailed'), 'warn')
  } finally {
    if (sequence === requestSeq) energy.loading = false
  }
}

function notify(message: string, tone: 'default' | 'warn' = 'default'): void {
  energy.toast.message = message
  energy.toast.tone = tone
  energy.toast.visible = true
  window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    energy.toast.visible = false
  }, 2800)
}

async function refreshData(): Promise<void> {
  if (!energy.connected) {
    notify(t('toast.loginRequired'), 'warn')
    return
  }
  try {
    const [homes, model, appliances] = await Promise.all([
      api.allHouseholds(),
      api.model(),
      api.appliances()
    ])
    if (!homes.length) {
      throw new Error(t('toast.noAccessibleHomes'))
    }
    energy.households = homes
    energy.appliances = appliances
    normalizeFilterMode()
    energy.modelInfo = model
    const accessibleIds = new Set(homes.map((home) => home.household_id))
    energy.selectedIds = energy.selectedIds.filter((id) => accessibleIds.has(id))
    if (!energy.selectedIds.length) {
      energy.selectedIds = homes
        .slice(0, Math.min(3, homes.length))
        .map((home) => home.household_id)
    }
    resetPredictionOutput()
    await loadLiveData()
    notify(t('toast.refreshed'))
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      handleSessionExpired()
      return
    }
    notify(errorMessage(error), 'warn')
  }
}

async function toggleHousehold(id: number): Promise<void> {
  if (!energy.connected) {
    notify(t('toast.loginRequired'), 'warn')
    return
  }
  const index = energy.selectedIds.indexOf(id)
  if (index >= 0) {
    if (energy.selectedIds.length === 1) {
      notify(t('toast.minOneHome'), 'warn')
      return
    }
    energy.selectedIds.splice(index, 1)
  } else {
    if (energy.selectedIds.length >= 5) {
      notify(t('toast.maxFiveHomes'), 'warn')
      return
    }
    energy.selectedIds.push(id)
  }
  resetPredictionOutput()
  await loadLiveData()
}

async function setRange(mode: RangeMode): Promise<void> {
  if (energy.rangeMode === mode) return
  energy.rangeMode = mode
  await loadLiveData()
}

async function setFilter(mode: FilterMode): Promise<void> {
  if (!filterAvailable(mode)) {
    notify(t('toast.filterUnavailable'), 'warn')
    return
  }
  energy.filterMode = mode
  await loadLiveData()
}

function setShowAverage(value: boolean): void {
  energy.showAverage = value
}

function handleSessionExpired(): void {
  setAccessToken(null)
  clearData()
  energy.authStatus = 'anonymous'
  energy.apiError = t('toast.sessionExpired')
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'AUTH_INVALID_CREDENTIALS') {
      return t('error.authInvalid')
    }
    if (error.code === 'DATASOURCE_NOT_FOUND') {
      return t('error.datasourceNotFound')
    }
    if (error.code === 'DATASOURCE_UNAVAILABLE') {
      return t('error.datasourceUnavailable')
    }
    if (error.code === 'NETWORK_ERROR') {
      return t('error.network')
    }
    return error.message
  }
  return error instanceof Error ? error.message : t('error.unreachable')
}

async function loadDataSources(): Promise<void> {
  try {
    const sources = await api.dataSources()
    energy.dataSources = sources
    const current = sources.find((source) => source.id === energy.dataSourceId)
    if (!current) {
      const fallback =
        sources.find((source) => source.available && source.is_default) ||
        sources.find((source) => source.available) ||
        sources[0]
      if (fallback) selectDataSource(fallback.id)
      else energy.dataSourceName = ''
    } else {
      energy.dataSourceName = current.name
    }
  } catch (error) {
    notify(errorMessage(error), 'warn')
  }
}

function selectDataSource(id: string): void {
  energy.dataSourceId = id || 'default'
  setDataSourceId(energy.dataSourceId)
  const match = energy.dataSources.find(
    (source) => source.id === energy.dataSourceId
  )
  energy.dataSourceName = match ? match.name : ''
}

function authStatusForError(error: unknown): AuthStatus {
  if (
    error instanceof ApiError &&
    (error.status === 0 || error.status >= 500)
  ) {
    return 'offline'
  }
  return 'anonymous'
}

async function connectApi(
  base: string,
  username: string,
  password: string,
  dataSource?: string
): Promise<boolean> {
  energy.apiBusy = true
  energy.apiError = ''
  energy.authStatus = 'connecting'
  const normalizedBase = base.trim().replace(/\/+$/, '')
  const target = (dataSource || energy.dataSourceId || 'default').trim() || 'default'
  try {
    setApiBase(normalizedBase)
    energy.apiBase = normalizedBase
    selectDataSource(target)
    const login = await api.login(username, password, target)
    setAccessToken(login.access_token)
    energy.dataSourceId = login.data_source
    energy.dataSourceName = login.data_source_name
    setDataSourceId(login.data_source)
    energy.user = login.user
    energy.user = await api.me()
    const [homes, model, appliances] = await Promise.all([
      api.allHouseholds(),
      api.model(),
      api.appliances()
    ])
    if (!homes.length) throw new Error(t('toast.noAccessibleHomes'))
    energy.households = homes
    energy.appliances = appliances
    normalizeFilterMode()
    energy.selectedIds = homes
      .slice(0, Math.min(3, homes.length))
      .map((home) => home.household_id)
    energy.modelInfo = model
    energy.connected = true
    energy.authStatus = 'authenticated'
    resetPredictionOutput()
    await loadLiveData()
    notify(t('toast.loginSuccess', { name: energy.user.display_name || energy.user.username }))
    return true
  } catch (error) {
    setAccessToken(null)
    clearData()
    energy.authStatus = authStatusForError(error)
    energy.apiError = errorMessage(error)
    return false
  } finally {
    energy.apiBusy = false
  }
}

function disconnectApi(): void {
  setAccessToken(null)
  clearData()
  energy.authStatus = 'anonymous'
  energy.apiError = ''
  notify(t('toast.loggedOut'))
}

async function restoreSession(): Promise<void> {
  const token = getAccessToken()
  if (!token) {
    energy.authStatus = 'anonymous'
    return
  }
  energy.authStatus = 'connecting'
  try {
    const [me, homes, model, appliances] = await Promise.all([
      api.me(),
      api.allHouseholds(),
      api.model(),
      api.appliances()
    ])
    if (!homes.length) throw new Error(t('toast.noAccessibleHomes'))
    energy.user = me
    energy.dataSourceId = me.data_source
    energy.dataSourceName = me.data_source_name
    setDataSourceId(me.data_source)
    energy.households = homes
    energy.appliances = appliances
    normalizeFilterMode()
    energy.selectedIds = homes
      .slice(0, Math.min(3, homes.length))
      .map((home) => home.household_id)
    energy.modelInfo = model
    energy.connected = true
    energy.authStatus = 'authenticated'
    resetPredictionOutput()
    await loadLiveData()
  } catch (error) {
    setAccessToken(null)
    clearData()
    energy.authStatus = authStatusForError(error)
    energy.apiError = errorMessage(error)
  }
}

function changePopulation(delta: number): void {
  energy.prediction.size = Math.min(20, Math.max(1, Number(energy.prediction.size || 1) + delta))
}

function normalizePopulation(): void {
  energy.prediction.size = Math.min(20, Math.max(1, Math.round(Number(energy.prediction.size) || 1)))
}

function selectPredictionHousehold(householdId: number): void {
  const household = energy.households.find((home) => home.household_id === householdId)
  if (!household) return
  energy.prediction.householdId = household.household_id
  energy.prediction.size = Math.min(
    20,
    Math.max(1, Math.round(Number(household.size_median) || 1))
  )
  resetPredictionOutput()
}

function selectPredictionMonth(period: string): void {
  energy.prediction.selectedMonth = period
}

async function runPrediction(): Promise<void> {
  if (!energy.connected) {
    notify(t('toast.loginRequired'), 'warn')
    return
  }
  const householdId = energy.prediction.householdId
  if (householdId === null) {
    notify(t('toast.selectPredictionHome'), 'warn')
    return
  }
  normalizePopulation()
  energy.prediction.loading = true
  try {
    const result = await api.predict({
      household_id: householdId,
      household_size: energy.prediction.size
    })
    energy.prediction.lastPrediction = result
    energy.prediction.selectedMonth = result.months[0]?.period ?? null
    if (result.warnings.length) notify(result.warnings[0], 'warn')
    else notify(t('toast.predictionDone'))
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      handleSessionExpired()
      return
    }
    notify(errorMessage(error), 'warn')
  } finally {
    energy.prediction.loading = false
  }
}

async function exportReport(granularity: 'month' | 'year' = 'month'): Promise<void> {
  if (!energy.connected) {
    notify(t('toast.loginRequired'), 'warn')
    return
  }
  try {
    const range = rangeParams()
    const params = new URLSearchParams()
    energy.selectedIds.forEach((id) => params.append('household_ids', String(id)))
    params.set('granularity', granularity)
    params.set('start_date', range.start)
    params.set('end_date', range.end)
    params.set('format', 'csv')
    const excluded = excludedApplianceId()
    if (excluded) params.append('exclude_appliance_ids', String(excluded))
    const blob = await api.report(params)
    const filename = `consumption_report_${range.start}_${range.end}.csv`
    downloadBlob(blob, filename)
    energy.recentReports.unshift({
      name: filename,
      time: 'justNow',
      size: `${Math.max(0.1, blob.size / 1024).toFixed(1)} KB`
    })
    energy.recentReports = energy.recentReports.slice(0, 3)
    notify(t('toast.reportDownloading'))
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      handleSessionExpired()
      return
    }
    notify(errorMessage(error), 'warn')
  }
}

export function useEnergyStore() {
  return {
    state: energy,
    selectedHouseholds,
    activeEndDate,
    granularity,
    filterLabel,
    filterAvailable,
    rangeParams,
    colorForHousehold,
    toggleHousehold,
    setRange,
    setFilter,
    setShowAverage,
    refreshData,
    connectApi,
    disconnectApi,
    loadDataSources,
    selectDataSource,
    runPrediction,
    selectPredictionMonth,
    exportReport,
    changePopulation,
    normalizePopulation,
    selectPredictionHousehold,
    notify
  }
}

export function initializeEnergyStore(): void {
  watch(
    () => [energy.prediction.householdId, energy.prediction.size],
    () => resetPredictionOutput()
  )
  void restoreSession()
}
