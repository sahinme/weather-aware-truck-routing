import type { Checkpoint, RiskKey, RouteOption } from '../api/types'

export type LngLat = [number, number]

/** Decode a Google-style encoded polyline into [lng, lat] pairs (GeoJSON order). */
export function decodePolyline(encoded: string, precision = 6): LngLat[] {
  const factor = 10 ** precision
  const out: LngLat[] = []
  let index = 0
  let lat = 0
  let lng = 0
  while (index < encoded.length) {
    for (let axis = 0; axis < 2; axis++) {
      let shift = 0
      let result = 0
      let byte: number
      do {
        byte = encoded.charCodeAt(index++) - 63
        result |= (byte & 0x1f) << shift
        shift += 5
      } while (byte >= 0x20)
      const delta = result & 1 ? ~(result >> 1) : result >> 1
      if (axis === 0) lat += delta
      else lng += delta
    }
    out.push([lng / factor, lat / factor])
  }
  return out
}

/** Largest i with arr[i] <= x (arr ascending); -1 if x < arr[0]. */
export function bisectRight(arr: ArrayLike<number>, x: number): number {
  let lo = 0
  let hi = arr.length
  while (lo < hi) {
    const mid = (lo + hi) >>> 1
    if (arr[mid] <= x) lo = mid + 1
    else hi = mid
  }
  return lo - 1
}

export interface TruckState {
  position: LngLat
  mile: number
  status: 'waiting' | 'driving' | 'resting' | 'arrived'
}

/**
 * Where the truck is `offsetS` seconds after departure. Vertex offsets already include
 * HOS stops (the truck holds position while the clock advances), so interpolating on
 * time is exact for the simplified line.
 */
export function truckAt(
  coords: LngLat[],
  vertexOffsets: number[],
  vertexMiles: number[],
  offsetS: number,
): TruckState {
  const last = coords.length - 1
  if (offsetS <= 0) return { position: coords[0], mile: 0, status: 'waiting' }
  if (offsetS >= vertexOffsets[last]) {
    return { position: coords[last], mile: vertexMiles[last], status: 'arrived' }
  }
  const i = bisectRight(vertexOffsets, offsetS)
  const t0 = vertexOffsets[i]
  const t1 = vertexOffsets[i + 1]
  const f = t1 > t0 ? (offsetS - t0) / (t1 - t0) : 0
  const [x0, y0] = coords[i]
  const [x1, y1] = coords[i + 1]
  const mile = vertexMiles[i] + f * (vertexMiles[i + 1] - vertexMiles[i])
  // The backend inserts each HOS stop as two vertices at the same mile (start, end).
  const resting = t1 > t0 && vertexMiles[i + 1] === vertexMiles[i]
  return {
    position: [x0 + f * (x1 - x0), y0 + f * (y1 - y0)],
    mile,
    status: resting ? 'resting' : 'driving',
  }
}

export interface RiskSegment {
  level: RiskKey
  coords: LngLat[]
}

/**
 * Split a route line into runs of equal risk, using each checkpoint's coverage interval
 * (the stretch half-way to its neighbours) — the same attribution the backend uses to
 * count "miles by risk level".
 */
export function riskSegments(route: RouteOption, coords: LngLat[]): RiskSegment[] {
  const miles = route.vertex_miles
  const segments: RiskSegment[] = []
  const pointAt = (mile: number): LngLat => {
    const i = Math.max(0, Math.min(bisectRight(miles, mile), miles.length - 2))
    const span = miles[i + 1] - miles[i]
    const f = span > 0 ? Math.min(1, Math.max(0, (mile - miles[i]) / span)) : 0
    return [
      coords[i][0] + f * (coords[i + 1][0] - coords[i][0]),
      coords[i][1] + f * (coords[i + 1][1] - coords[i][1]),
    ]
  }
  const runs = mergeRuns(route.checkpoints)
  for (const run of runs) {
    const line: LngLat[] = [pointAt(run.from)]
    for (let i = 0; i < miles.length; i++) {
      if (miles[i] > run.from && miles[i] < run.to) line.push(coords[i])
    }
    line.push(pointAt(run.to))
    segments.push({ level: run.level, coords: line })
  }
  return segments
}

function mergeRuns(checkpoints: Checkpoint[]) {
  const runs: Array<{ level: RiskKey; from: number; to: number }> = []
  for (const cp of checkpoints) {
    const prev = runs[runs.length - 1]
    if (prev && prev.level === cp.risk.level) prev.to = cp.covers_mi[1]
    else runs.push({ level: cp.risk.level, from: cp.covers_mi[0], to: cp.covers_mi[1] })
  }
  return runs
}

export function boundsOf(lines: LngLat[][]): [LngLat, LngLat] {
  let w = Infinity
  let s = Infinity
  let e = -Infinity
  let n = -Infinity
  for (const line of lines) {
    for (const [x, y] of line) {
      if (x < w) w = x
      if (x > e) e = x
      if (y < s) s = y
      if (y > n) n = y
    }
  }
  return [
    [w, s],
    [e, n],
  ]
}
