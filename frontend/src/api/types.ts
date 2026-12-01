export type Role = 'user' | 'admin'
export type Granularity = 'day' | 'month' | 'year'

export interface AuthUser {
  id: number
  username: string
  display_name: string | null
  role: Role
}

export interface CurrentUser extends AuthUser {
  is_active: boolean
  data_source: string
  data_source_name: string
}

export interface LoginResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: AuthUser
  data_source: string
  data_source_name: string
}

export interface DataSourceInfo {
  id: string
  name: string
  is_default: boolean
  available: boolean
  created_at: string | null
  household_count: number
}

export interface DataSourceDetail extends DataSourceInfo {
  created_by: string | null
  import_filename: string | null
  reading_count: number
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface AdminUser extends AuthUser {
  is_active: boolean
  household_count: number
}

export interface CreateUserPayload {
  username: string
  password: string
  display_name?: string | null
  role: Role
}

export interface UpdateUserPayload {
  display_name?: string | null
  role?: Role
  is_active?: boolean
}

export interface Household {
  household_id: number
  display_name: string
  size_median: number | null
  avg_temp_c: number | null
  avg_daily_kwh: number | null
  reading_count: number
  first_date: string | null
  last_date: string | null
  owner_user_id?: number | null
}

export interface Appliance {
  appliance_id: number
  name: string
  reading_count: number
  avg_energy_kwh: number | null
}

export interface SeriesItem {
  household_id: number
  display_name: string
  period: string
  kwh: number
  reading_count: number
  color_index: number
}

export interface SeriesResponse {
  granularity: Granularity
  start_date: string
  end_date: string
  items: SeriesItem[]
  meta: {
    unit: string
    max_households: number
    excluded_appliance_ids: number[]
  }
}

export interface AveragePoint {
  period: string
  avg_kwh: number
  household_count: number
  expected_households: number
}

export interface AverageResponse {
  granularity: Granularity
  scope: 'all' | 'accessible'
  items: AveragePoint[]
  meta: {
    unit: string
    excluded_appliance_ids: number[]
  }
}

export interface BreakdownItem {
  appliance_id: number
  appliance_name: string
  kwh: number
  share: number
}

export interface BreakdownResponse {
  household_id: number | null
  household_ids: number[]
  start_date: string
  end_date: string
  total_kwh: number
  items: BreakdownItem[]
}

export interface ModelInfo {
  version: string
  trained_at: string | null
  target: string
  location?: string
  dataset?: string | null
  input_fields: string[]
  features: string[]
  metrics: {
    mae: number | null
    rmse: number | null
    r2: number | null
    share_mae?: number | null
    profile_rmse_kw?: number | null
  }
  training_rows: number
  validation_rows: number
  level_model?: string
  shape_model?: string
  gap_start?: number
  gap_decay?: number
  weights?: Record<string, number>
  notes?: string | null
}

export interface PredictRequest {
  household_id: number
  household_size?: number
}

export interface PredictHistoryPoint {
  period: string
  daily_average_energy_kwh: number
  reading_days: number
}

export type TemperatureSource =
  | 'open-meteo-archive'
  | 'open-meteo-climatology'
  | 'local-reference'
  | 'builtin'

export interface PredictMonth {
  period: string
  daily_average_energy_kwh: number
  monthly_energy_estimate_kwh: number
  days_assumed: number
  temperature_c: number
  temperature_source: TemperatureSource
  gap_months: number | null
  average_daily_power_curve_kw: number[]
  level_model: string
  shape_model: string
  shape_basis: 'observed' | 'unavailable'
}

export interface PredictResponse {
  household_id: number
  display_name: string
  household_size: number
  anchor_month: string | null
  last_reading_date: string | null
  history: PredictHistoryPoint[]
  months: PredictMonth[]
  location: string
  model_version: string
  warnings: string[]
}

export interface ImportHistoryItem {
  import_id: number
  filename: string
  status: 'running' | 'completed' | 'failed' | 'dry_run'
  total_rows: number
  inserted_rows: number
  rejected_rows: number
  imported_at: string
}

export interface ImportResponse {
  import_id: number
  status: 'completed' | 'dry_run'
  filename: string
  total_rows: number
  inserted_rows: number
  rejected_rows: number
  duplicate_rows: number
  quality_flagged_rows: number
  data_source: string | null
  data_source_name: string | null
}

export interface RangeOption {
  id: '7d' | '30d' | '12m' | '5y'
  label: string
}

export interface HouseholdSeries {
  household_id: number
  display_name: string
  color_index: number
  points: Array<{
    period: string
    kwh: number | null
  }>
}

export interface AverageSeriesPoint {
  period: string
  avg_kwh: number
}
