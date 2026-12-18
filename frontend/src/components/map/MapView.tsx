import Box from '@mui/material/Box'
import * as maplibregl from 'maplibre-gl'
import {
  type CanvasSource,
  type ExpressionSpecification,
  type Map as MlMap,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useHeatmap } from '../../api/queries'
import type { HeatmapResponse, PlanResponse } from '../../api/types'
import { boundsOf, truckAt } from '../../domain/geo'
import { HeatmapFrames } from '../../domain/heatmap'
import { focusCheckpointAtEta } from '../../state/actions'
import { timelineStart, useUi } from '../../state/store'
import {
  addOverlayLayers,
  BASEMAP_STYLE,
  decodeRoutes,
  type DecodedRoute,
  LYR,
  SRC,
  setCheckpoints,
  setRoutes,
  setSelectedRisk,
} from './layers'
import {
  checkpointPopupHtml,
  endpointMarker,
  stopMarker,
  truckMarker,
  updateTruck,
} from './markers'

// MapLibre v6 + Vite: the worker must be bundled and its URL registered once.
maplibregl.setWorkerUrl(workerUrl)

const FIT_PADDING = { top: 70, bottom: 190, left: 70, right: 70 }

interface HeatmapRuntime {
  frames: HeatmapFrames
  grid: HTMLCanvasElement
  gridCtx: CanvasRenderingContext2D
  canvas: HTMLCanvasElement
  ctx: CanvasRenderingContext2D
  scratch: ImageData
}

export function MapView() {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MlMap | null>(null)
  const [ready, setReady] = useState(false)

  const plan = useUi((s) => s.plan)
  const selectedId = useUi((s) => s.selectedRouteId)
  const hoveredId = useUi((s) => s.hoveredRouteId)
  const heatmapVisible = useUi((s) => s.heatmapVisible)
  const focused = useUi((s) => s.focusedCheckpoint)
  const heatmap = useHeatmap(plan).data ?? null
  const decoded = useMemo(() => (plan ? decodeRoutes(plan) : []), [plan])

  const heatRef = useRef<HeatmapRuntime | null>(null)
  const trucksRef = useRef<Map<string, maplibregl.Marker>>(new Map())
  const pinnedPopup = useRef<maplibregl.Popup | null>(null)

  // ---- map lifecycle ------------------------------------------------------------
  useEffect(() => {
    const map = new maplibregl.Map({
      container: containerRef.current!,
      style: BASEMAP_STYLE,
      center: [-96, 38.5],
      zoom: 3.6,
      attributionControl: { compact: true },
      fadeDuration: 0,
    })
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'top-left')
    map.on('load', () => {
      addOverlayLayers(map)
      bindInteractions(map)
      setReady(true)
    })
    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // ---- plan: endpoints, trucks, camera ------------------------------------------
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    pinnedPopup.current?.remove()
    if (!plan) return
    const coords = decoded[0]?.coords ?? []
    const markers = [
      endpointMarker(map, coords[0], 'origin'),
      endpointMarker(map, coords[coords.length - 1], 'dest'),
    ]
    trucksRef.current = new Map(plan.routes.map((r) => [r.id, truckMarker(map, r.id)]))
    updateTrucks(plan, decoded, trucksRef.current, useUi.getState().hour, selectedIdNow())
    map.fitBounds(boundsOf(decoded.map((d) => d.coords)), {
      padding: FIT_PADDING,
      duration: 900,
    })
    return () => {
      markers.forEach((m) => m.remove())
      trucksRef.current.forEach((m) => m.remove())
      trucksRef.current.clear()
    }
  }, [ready, plan, decoded])

  // ---- selection: route styling, risk segments, checkpoints, HOS stops -----------
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || !plan) return
    setRoutes(map, decoded, selectedId)
    setSelectedRisk(map, plan, decoded, selectedId)
    setCheckpoints(map, plan, selectedId)
    updateTrucks(plan, decoded, trucksRef.current, useUi.getState().hour, selectedId)
    const route = plan.routes.find((r) => r.id === selectedId)
    const stops = (route?.stops ?? []).map((s) => stopMarker(map, s))
    return () => stops.forEach((m) => m.remove())
  }, [ready, plan, decoded, selectedId])

  // ---- hover highlight -------------------------------------------------------------
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    const isHovered: ExpressionSpecification = ['==', ['get', 'id'], hoveredId ?? '']
    map.setPaintProperty(LYR.routeLine, 'line-width', ['case', isHovered, 7, 4])
    map.setPaintProperty(LYR.routeLine, 'line-opacity', ['case', isHovered, 0.95, 0.7])
  }, [ready, hoveredId])

  // ---- heatmap: canvas source per grid, frames redrawn imperatively -------------
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || !heatmap) return
    const runtime = createHeatmapRuntime(heatmap)
    heatRef.current = runtime
    const { west, north, east, south } = heatmap.bounds
    map.addSource(SRC.heatmap, {
      type: 'canvas',
      canvas: runtime.canvas,
      animate: false,
      coordinates: [
        [west, north],
        [east, north],
        [east, south],
        [west, south],
      ],
    })
    map.addLayer(
      {
        id: LYR.heatmap,
        type: 'raster',
        source: SRC.heatmap,
        layout: { visibility: useUi.getState().heatmapVisible ? 'visible' : 'none' },
        paint: { 'raster-resampling': 'linear', 'raster-fade-duration': 0, 'raster-opacity': 1 },
      },
      LYR.routeCasing,
    )
    drawHeatmap(map, runtime)
    return () => {
      heatRef.current = null
      if (map.getLayer(LYR.heatmap)) map.removeLayer(LYR.heatmap)
      if (map.getSource(SRC.heatmap)) map.removeSource(SRC.heatmap)
    }
  }, [ready, heatmap])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || !map.getLayer(LYR.heatmap)) return
    map.setLayoutProperty(LYR.heatmap, 'visibility', heatmapVisible ? 'visible' : 'none')
  }, [ready, heatmapVisible, heatmap])

  // ---- slider / layer changes: no React render, just pixels and marker moves ---
  const decodedRef = useRef<DecodedRoute[]>(decoded)
  useEffect(() => {
    decodedRef.current = decoded
  }, [decoded])
  useEffect(() => {
    return useUi.subscribe((s, prev) => {
      const map = mapRef.current
      if (!map || !s.plan) return
      const hourChanged = s.hour !== prev.hour
      if ((hourChanged || s.heatmapLayer !== prev.heatmapLayer) && heatRef.current) {
        drawHeatmap(map, heatRef.current)
      }
      if (hourChanged) {
        updateTrucks(s.plan, decodedRef.current, trucksRef.current, s.hour, s.selectedRouteId)
      }
    })
  }, [])
  // ---- focused checkpoint (from table or map click): pinned popup + camera -------
  useEffect(() => {
    const map = mapRef.current
    pinnedPopup.current?.remove()
    if (!ready || !map || !plan || !focused) return
    const route = plan.routes.find((r) => r.id === focused.routeId)
    const cp = route?.checkpoints[focused.index]
    if (!route || !cp) return
    pinnedPopup.current = new maplibregl.Popup({ offset: 10, maxWidth: '280px' })
      .setLngLat([cp.lon, cp.lat])
      .setHTML(checkpointPopupHtml(route, cp))
      .addTo(map)
    if (!map.getBounds().contains([cp.lon, cp.lat])) {
      map.easeTo({ center: [cp.lon, cp.lat], duration: 600 })
    }
  }, [ready, plan, focused])

  return <Box ref={containerRef} sx={{ position: 'absolute', inset: 0 }} />
}

function selectedIdNow() {
  return useUi.getState().selectedRouteId
}

// ---------------------------------------------------------------------------------

function bindInteractions(map: MlMap) {
  const hoverPopup = new maplibregl.Popup({
    closeButton: false,
    closeOnClick: false,
    offset: 10,
    maxWidth: '280px',
    className: 'twr-hover-popup',
  })

  map.on('mousemove', LYR.routeHit, (e: MapLayerMouseEvent) => {
    const id = e.features?.[0]?.properties?.id as string | undefined
    map.getCanvas().style.cursor = 'pointer'
    if (id && useUi.getState().hoveredRouteId !== id) useUi.getState().hoverRoute(id)
  })
  map.on('mouseleave', LYR.routeHit, () => {
    map.getCanvas().style.cursor = ''
    useUi.getState().hoverRoute(null)
  })
  map.on('click', LYR.routeHit, (e) => {
    const id = e.features?.[0]?.properties?.id as string | undefined
    if (id) useUi.getState().selectRoute(id)
  })

  const checkpointAt = (e: MapLayerMouseEvent) => {
    const props = e.features?.[0]?.properties
    const plan = useUi.getState().plan
    const route = plan?.routes.find((r) => r.id === props?.route)
    const cp = route?.checkpoints[Number(props?.index)]
    return route && cp ? { route, cp } : null
  }
  map.on('mousemove', LYR.checkpoints, (e) => {
    const hit = checkpointAt(e)
    if (!hit) return
    map.getCanvas().style.cursor = 'pointer'
    hoverPopup
      .setLngLat([hit.cp.lon, hit.cp.lat])
      .setHTML(checkpointPopupHtml(hit.route, hit.cp))
      .addTo(map)
  })
  map.on('mouseleave', LYR.checkpoints, () => {
    map.getCanvas().style.cursor = ''
    hoverPopup.remove()
  })
  map.on('click', LYR.checkpoints, (e) => {
    const hit = checkpointAt(e)
    if (!hit) return
    hoverPopup.remove()
    focusCheckpointAtEta(hit.route.id, hit.cp.index)
  })
}

/**
 * Two canvases: `grid` holds one pixel per forecast cell; `canvas` (the map source) is an
 * upsampled, slightly blurred copy, so cell edges and the corridor border read as a
 * smooth field rather than blocks. Both are tiny, so a redraw costs well under 1 ms.
 */
const UPSAMPLE = 8

function createHeatmapRuntime(data: HeatmapResponse): HeatmapRuntime {
  const grid = document.createElement('canvas')
  grid.width = data.cols
  grid.height = data.rows
  const canvas = document.createElement('canvas')
  canvas.width = data.cols * UPSAMPLE
  canvas.height = data.rows * UPSAMPLE
  const ctx = canvas.getContext('2d')!
  ctx.imageSmoothingEnabled = true
  ctx.imageSmoothingQuality = 'high'
  ctx.filter = `blur(${UPSAMPLE * 0.45}px)`
  return {
    frames: new HeatmapFrames(data),
    grid,
    gridCtx: grid.getContext('2d')!,
    canvas,
    ctx,
    scratch: new ImageData(data.cols, data.rows),
  }
}

/** Paint the frame for the current (fractional) hour: a cross-fade of two hourly frames. */
function drawHeatmap(map: MlMap, rt: HeatmapRuntime) {
  const { hour, heatmapLayer } = useUi.getState()
  const last = rt.frames.hours - 1
  const h0 = Math.min(Math.floor(hour), last)
  const h1 = Math.min(h0 + 1, last)
  const f = hour - h0
  const a = rt.frames.frame(heatmapLayer, h0).data
  if (f < 0.01 || h0 === h1) {
    rt.scratch.data.set(a)
  } else {
    const b = rt.frames.frame(heatmapLayer, h1).data
    const out = rt.scratch.data
    for (let i = 0; i < out.length; i++) out[i] = a[i] + (b[i] - a[i]) * f
  }
  rt.gridCtx.putImageData(rt.scratch, 0, 0)
  rt.ctx.clearRect(0, 0, rt.canvas.width, rt.canvas.height)
  rt.ctx.drawImage(rt.grid, 0, 0, rt.canvas.width, rt.canvas.height)
  const source = map.getSource(SRC.heatmap) as CanvasSource | undefined
  if (!source) return
  // A static canvas source re-uploads its texture on play(); pause() freezes it again.
  source.play()
  source.pause()
  map.triggerRepaint()
}

function updateTrucks(
  plan: PlanResponse,
  decoded: DecodedRoute[],
  markers: Map<string, maplibregl.Marker>,
  hour: number,
  selectedId: string | null,
) {
  const offsetS =
    (timelineStart(plan) + hour * 3_600_000 - new Date(plan.meta.departure_time).getTime()) / 1000
  for (const route of plan.routes) {
    const marker = markers.get(route.id)
    const coords = decoded.find((d) => d.id === route.id)?.coords
    if (!marker || !coords) continue
    updateTruck(
      marker,
      truckAt(coords, route.vertex_offsets_s, route.vertex_miles, offsetS),
      route.id === selectedId,
    )
  }
}
