import { create } from 'zustand'
import type { HeatmapLayerKey, PlanResponse } from '../api/types'

export const MAX_HOUR = 48

interface UiState {
  plan: PlanResponse | null
  selectedRouteId: string | null
  hoveredRouteId: string | null
  focusedCheckpoint: { routeId: string; index: number } | null
  /** Forecast slider position: hours after floor(departure), 0–48. */
  hour: number
  playing: boolean
  heatmapLayer: HeatmapLayerKey
  heatmapVisible: boolean

  setPlan: (plan: PlanResponse | null) => void
  selectRoute: (id: string) => void
  hoverRoute: (id: string | null) => void
  focusCheckpoint: (routeId: string, index: number | null) => void
  setHour: (hour: number) => void
  setPlaying: (playing: boolean) => void
  setHeatmapLayer: (layer: HeatmapLayerKey) => void
  setHeatmapVisible: (visible: boolean) => void
}

/**
 * UI state lives outside React so the map can subscribe to slices imperatively
 * (e.g. the hour) without re-rendering the component tree on every slider tick.
 */
export const useUi = create<UiState>((set) => ({
  plan: null,
  selectedRouteId: null,
  hoveredRouteId: null,
  focusedCheckpoint: null,
  hour: 0,
  playing: false,
  heatmapLayer: 'risk',
  heatmapVisible: true,

  setPlan: (plan) =>
    set({
      plan,
      selectedRouteId: plan?.recommendation.route_id ?? null,
      hoveredRouteId: null,
      focusedCheckpoint: null,
      hour: 0,
      playing: false,
    }),
  selectRoute: (id) => set({ selectedRouteId: id, focusedCheckpoint: null }),
  hoverRoute: (id) => set({ hoveredRouteId: id }),
  focusCheckpoint: (routeId, index) =>
    set(
      index == null
        ? { focusedCheckpoint: null }
        : { focusedCheckpoint: { routeId, index }, selectedRouteId: routeId },
    ),
  setHour: (hour) => set({ hour: Math.max(0, Math.min(MAX_HOUR, hour)) }),
  setPlaying: (playing) => set({ playing }),
  setHeatmapLayer: (heatmapLayer) => set({ heatmapLayer }),
  setHeatmapVisible: (heatmapVisible) => set({ heatmapVisible }),
}))

export const selectedRoute = (s: UiState) =>
  s.plan?.routes.find((r) => r.id === s.selectedRouteId) ?? null

/** Start of the forecast timeline (departure floored to the hour, as on the server). */
export function timelineStart(plan: PlanResponse): number {
  const t = new Date(plan.meta.departure_time).getTime()
  return t - (t % 3_600_000)
}

// Dev-only handle for profiling the timeline from the console; stripped from production builds.
if (import.meta.env.DEV) (window as unknown as { __ui: typeof useUi }).__ui = useUi
