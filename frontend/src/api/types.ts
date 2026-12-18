// Mirrors the Django API contract (backend/planner/api/presenters.py).

export type RiskKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'
export type SampleInterval = 10 | 25 | 50

export interface Place {
  label: string
  lat: number
  lon: number
  kind?: string
}

export interface PlanRequest {
  origin: Place
  destination: Place
  departure_time: string
  load_weight_lb: number
  sample_interval_mi: SampleInterval
  apply_hos: boolean
}

export interface CheckpointWeather {
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
  temperature_f: number | null
  weather_code: number | null
}

export interface CheckpointRisk {
  level: RiskKey
  score: number
  wind: RiskKey
  rain: RiskKey
  snow: RiskKey
  load_rule_applied: boolean
  drivers: Array<'wind' | 'rain' | 'snow'>
  reasons: string[]
}

export interface Checkpoint {
  index: number
  mile: number
  lat: number
  lon: number
  eta: string
  eta_offset_s: number
  covers_mi: [number, number]
  weather: CheckpointWeather
  risk: CheckpointRisk
}

export interface DutyStop {
  kind: 'break' | 'rest'
  mile: number
  lat: number
  lon: number
  start: string
  end: string
}

export interface RouteOption {
  id: string
  rank: number
  recommended: boolean
  via: string[]
  provider: string
  distance_mi: number
  drive_s: number
  trip_s: number
  departure: string
  arrival: string
  geometry: string // polyline6
  vertex_miles: number[]
  vertex_offsets_s: number[]
  summary: {
    miles_by_level: Record<RiskKey, number>
    avg_risk: number
    max_level: RiskKey
  }
  checkpoints: Checkpoint[]
  stops: DutyStop[]
}

export interface Recommendation {
  route_id: string
  ranking: string[]
  deciding_criterion: string | null
  headline: string
  all_routes_blocked: boolean
  comparisons: Array<{ route_id: string; criterion: string | null; message: string }>
}

export interface PlanResponse {
  routes: RouteOption[]
  recommendation: Recommendation
  corridor: string[]
  meta: {
    provider: string
    notes: string[]
    departure_time: string
    load_weight_lb: number
    sample_interval_mi: SampleInterval
    apply_hos: boolean
    truck_speed_cap_mph: number
    generated_at: string
  }
}

export type HeatmapLayerKey = 'risk' | 'wind' | 'rain' | 'snow'

export interface HeatmapResponse {
  bounds: { west: number; north: number; east: number; south: number }
  cols: number
  rows: number
  cells: number[]
  hours: string[]
  layers: Record<HeatmapLayerKey, { scale: number; values: number[] }>
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    fields?: Record<string, unknown>
    service?: string
  }
}
