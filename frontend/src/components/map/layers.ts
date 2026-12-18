import type { FeatureCollection } from 'geojson'
import type { ExpressionSpecification, GeoJSONSource, Map as MlMap } from 'maplibre-gl'
import type { PlanResponse, RiskKey } from '../../api/types'
import { decodePolyline, riskSegments, type LngLat } from '../../domain/geo'
import { RISK_META, RISK_ORDER, routeColor } from '../../domain/risk'

export const BASEMAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'

export const SRC = {
  routes: 'routes',
  risk: 'route-risk',
  checkpoints: 'checkpoints',
  heatmap: 'heatmap',
} as const

export const LYR = {
  heatmap: 'heatmap-raster',
  routeHit: 'route-hit',
  routeCasing: 'route-casing',
  routeLine: 'route-line',
  riskCasing: 'risk-casing',
  riskLine: 'risk-line',
  checkpoints: 'checkpoint-circles',
} as const

const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] }

const riskColorExpr: ExpressionSpecification = [
  'match',
  ['get', 'level'],
  ...RISK_ORDER.flatMap((k) => [k, RISK_META[k].color]),
  '#888',
] as unknown as ExpressionSpecification

/** First label layer of the basemap: overlays go below it so place names stay legible. */
export function firstSymbolLayer(map: MlMap): string | undefined {
  return map.getStyle().layers.find((l) => l.type === 'symbol')?.id
}

export function addOverlayLayers(map: MlMap) {
  const beforeLabels = firstSymbolLayer(map)

  map.addSource(SRC.routes, { type: 'geojson', data: EMPTY })
  map.addSource(SRC.risk, { type: 'geojson', data: EMPTY, lineMetrics: false })
  map.addSource(SRC.checkpoints, { type: 'geojson', data: EMPTY })

  // Unselected routes: identity colour, thinner and translucent.
  map.addLayer(
    {
      id: LYR.routeCasing,
      type: 'line',
      source: SRC.routes,
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': '#ffffff', 'line-width': 7, 'line-opacity': 0.9 },
    },
    beforeLabels,
  )
  map.addLayer(
    {
      id: LYR.routeLine,
      type: 'line',
      source: SRC.routes,
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': ['get', 'color'], 'line-width': 4, 'line-opacity': 0.75 },
    },
    beforeLabels,
  )
  // Selected route: coloured by risk level along its length.
  map.addLayer(
    {
      id: LYR.riskCasing,
      type: 'line',
      source: SRC.risk,
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': '#0b2530', 'line-width': 10, 'line-opacity': 0.85 },
    },
    beforeLabels,
  )
  map.addLayer(
    {
      id: LYR.riskLine,
      type: 'line',
      source: SRC.risk,
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': riskColorExpr, 'line-width': 6 },
    },
    beforeLabels,
  )
  // Wide invisible line to make routes easy to hover and click.
  map.addLayer({
    id: LYR.routeHit,
    type: 'line',
    source: SRC.routes,
    paint: { 'line-color': '#000', 'line-width': 18, 'line-opacity': 0 },
  })
  map.addLayer({
    id: LYR.checkpoints,
    type: 'circle',
    source: SRC.checkpoints,
    paint: {
      'circle-color': riskColorExpr,
      'circle-radius': ['case', ['get', 'selected'], 5.5, 3],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': ['case', ['get', 'selected'], 1.75, 1],
      'circle-opacity': ['case', ['get', 'selected'], 1, 0.55],
      'circle-stroke-opacity': ['case', ['get', 'selected'], 1, 0.55],
    },
  })
}

export interface DecodedRoute {
  id: string
  coords: LngLat[]
}

export function decodeRoutes(plan: PlanResponse): DecodedRoute[] {
  return plan.routes.map((r) => ({ id: r.id, coords: decodePolyline(r.geometry) }))
}

export function setRoutes(map: MlMap, routes: DecodedRoute[], selectedId: string | null) {
  // The selected route is drawn separately, as risk-coloured segments.
  const features = routes
    .filter((r) => r.id !== selectedId)
    .map((r) => ({
      type: 'Feature' as const,
      properties: { id: r.id, color: routeColor(r.id) },
      geometry: { type: 'LineString' as const, coordinates: r.coords },
    }))
  ;(map.getSource(SRC.routes) as GeoJSONSource).setData({ type: 'FeatureCollection', features })
}

export function setSelectedRisk(
  map: MlMap,
  plan: PlanResponse,
  routes: DecodedRoute[],
  selectedId: string | null,
) {
  const route = plan.routes.find((r) => r.id === selectedId)
  const decoded = routes.find((r) => r.id === selectedId)
  const features =
    route && decoded
      ? riskSegments(route, decoded.coords).map((seg) => ({
          type: 'Feature' as const,
          properties: { level: seg.level },
          geometry: { type: 'LineString' as const, coordinates: seg.coords },
        }))
      : []
  ;(map.getSource(SRC.risk) as GeoJSONSource).setData({ type: 'FeatureCollection', features })
}

export function setCheckpoints(map: MlMap, plan: PlanResponse, selectedId: string | null) {
  const features = plan.routes.flatMap((route) =>
    route.checkpoints.map((cp) => ({
      type: 'Feature' as const,
      properties: {
        route: route.id,
        index: cp.index,
        level: cp.risk.level as RiskKey,
        selected: route.id === selectedId,
      },
      geometry: { type: 'Point' as const, coordinates: [cp.lon, cp.lat] },
    })),
  )
  // Selected route's checkpoints last so they render (and hit-test) on top.
  features.sort((a, b) => Number(a.properties.selected) - Number(b.properties.selected))
  ;(map.getSource(SRC.checkpoints) as GeoJSONSource).setData({
    type: 'FeatureCollection',
    features,
  })
}
