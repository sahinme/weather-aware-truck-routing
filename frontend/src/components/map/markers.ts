import * as maplibregl from 'maplibre-gl'
import { type Map as MlMap } from 'maplibre-gl'
import type { Checkpoint, DutyStop, RouteOption } from '../../api/types'
import { fmtClock, fmtDuration, fmtRate, fmtWind, weatherLabel } from '../../domain/format'
import type { TruckState } from '../../domain/geo'
import { RISK_META, routeColor } from '../../domain/risk'

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

function el(className: string, html: string): HTMLDivElement {
  const div = document.createElement('div')
  div.className = className
  div.innerHTML = html
  return div
}

export function endpointMarker(map: MlMap, lngLat: [number, number], kind: 'origin' | 'dest') {
  const node = el(`twr-pin twr-pin--${kind}`, `<span>${kind === 'origin' ? 'A' : 'B'}</span>`)
  return new maplibregl.Marker({ element: node, anchor: 'bottom' }).setLngLat(lngLat).addTo(map)
}

const ICON_BREAK =
  '<svg viewBox="0 0 24 24" width="13" height="13"><path fill="currentColor" d="M4 19h14v2H4zM20 8h-2V5H4v8a4 4 0 0 0 4 4h6a4 4 0 0 0 4-4v-1h2a2 2 0 0 0 2-2v-1a2 2 0 0 0-2-2zm0 3h-2V9h2z"/></svg>'
const ICON_REST =
  '<svg viewBox="0 0 24 24" width="13" height="13"><path fill="currentColor" d="M12.3 2a9 9 0 1 0 9.7 11.9A7 7 0 0 1 12.3 2z"/></svg>'

export function stopMarker(map: MlMap, stop: DutyStop) {
  const node = el(`twr-stop twr-stop--${stop.kind}`, stop.kind === 'rest' ? ICON_REST : ICON_BREAK)
  const label = stop.kind === 'rest' ? '10-hour rest (HOS)' : '30-minute break (HOS)'
  node.title = `${label} · mile ${Math.round(stop.mile)} · ${fmtClock(stop.start)} – ${fmtClock(stop.end)}`
  return new maplibregl.Marker({ element: node }).setLngLat([stop.lon, stop.lat]).addTo(map)
}

export function truckMarker(map: MlMap, routeId: string) {
  const node = el('twr-truck', `<span>${esc(routeId)}</span>`)
  node.style.setProperty('--route-color', routeColor(routeId))
  return new maplibregl.Marker({ element: node }).setLngLat([0, 0]).addTo(map)
}

export function updateTruck(marker: maplibregl.Marker, state: TruckState, selected: boolean) {
  marker.setLngLat(state.position)
  const node = marker.getElement()
  node.dataset.status = state.status
  node.dataset.selected = String(selected)
}

export function checkpointPopupHtml(route: RouteOption, cp: Checkpoint): string {
  const w = cp.weather
  const r = cp.risk
  const meta = RISK_META[r.level]
  const reasons = r.reasons.length
    ? `<ul class="twr-pop__reasons">${r.reasons.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`
    : '<div class="twr-pop__calm">No hazardous conditions</div>'
  const temp = w.temperature_f == null ? '' : ` · ${w.temperature_f}°F`
  return `
    <div class="twr-pop">
      <div class="twr-pop__head">
        <span class="twr-pop__route" style="background:${routeColor(route.id)}">${esc(route.id)}</span>
        <strong>Mile ${Math.round(cp.mile)}</strong>
        <span class="twr-pop__risk" style="background:${meta.color};color:${meta.text}">${meta.label}</span>
      </div>
      <div class="twr-pop__eta">ETA ${esc(fmtClock(cp.eta))} · T+${esc(fmtDuration(cp.eta_offset_s))}</div>
      <div class="twr-pop__wx">${esc(weatherLabel(w.weather_code))}${temp}</div>
      <table class="twr-pop__table">
        <tr><td>Wind</td><td>${fmtWind(w.wind_mph)} <span class="twr-dim">gust ${fmtWind(w.gust_mph)}</span></td></tr>
        <tr><td>Rain</td><td>${fmtRate(w.rain_in_hr)}</td></tr>
        <tr><td>Snow</td><td>${fmtRate(w.snow_in_hr)}</td></tr>
      </table>
      ${reasons}
    </div>`
}
