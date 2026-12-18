import type { HeatmapLayerKey, HeatmapResponse } from '../api/types'

/**
 * Colour ramps for the corridor heatmap. Every ramp's stops sit on the risk thresholds of
 * its factor, so "orange" always means "this factor alone is High risk", whichever layer
 * is shown. Values below the first stop fade to transparent so calm areas stay readable.
 */
type Stop = [value: number, rgba: [number, number, number, number]]

const LOW: Stop[1] = [46, 158, 91, 0.2]
const MOD: Stop[1] = [233, 184, 36, 0.5]
const HIGH: Stop[1] = [240, 123, 22, 0.6]
const SEVERE: Stop[1] = [215, 38, 61, 0.68]
const NO_TRAVEL: Stop[1] = [107, 29, 143, 0.75]

export interface LayerSpec {
  label: string
  unit: string
  stops: Stop[]
  ticks: Array<{ value: number; label: string }>
  /** Upper end of the legend bar. */
  max: number
}

export const HEATMAP_LAYERS: Record<HeatmapLayerKey, LayerSpec> = {
  risk: {
    label: 'Risk',
    unit: 'level (load-aware)',
    stops: [
      [0, LOW],
      [1, MOD],
      [2, HIGH],
      [3, SEVERE],
      [4, NO_TRAVEL],
    ],
    ticks: [
      { value: 0, label: 'Low' },
      { value: 1, label: 'Mod' },
      { value: 2, label: 'High' },
      { value: 3, label: 'Sev' },
      { value: 4, label: 'No' },
    ],
    max: 4,
  },
  wind: {
    label: 'Wind',
    unit: 'mph',
    stops: [
      [10, [46, 158, 91, 0]],
      [18, LOW],
      [25, MOD],
      [35, HIGH],
      [45, SEVERE],
      [55, NO_TRAVEL],
    ],
    ticks: [
      { value: 10, label: '10' },
      { value: 25, label: '25' },
      { value: 35, label: '35' },
      { value: 45, label: '45' },
      { value: 55, label: '55' },
    ],
    max: 60,
  },
  rain: {
    label: 'Rain',
    unit: 'in/hr',
    stops: [
      [0, [46, 158, 91, 0]],
      [0.02, LOW],
      [0.1, MOD],
      [0.25, HIGH],
      [0.5, SEVERE],
      [1.0, NO_TRAVEL],
    ],
    ticks: [
      { value: 0.1, label: '.10' },
      { value: 0.25, label: '.25' },
      { value: 0.5, label: '.50' },
      { value: 1.0, label: '1.0' },
    ],
    max: 1.1,
  },
  snow: {
    label: 'Snow',
    unit: 'in/hr',
    stops: [
      [0, [46, 158, 91, 0]],
      [0.05, LOW],
      [0.5, MOD],
      [1.0, HIGH],
      [2.0, SEVERE],
      [3.0, NO_TRAVEL],
    ],
    ticks: [
      { value: 0.5, label: '0.5' },
      { value: 1, label: '1' },
      { value: 2, label: '2' },
      { value: 3, label: '3' },
    ],
    max: 3.2,
  },
}

/** Piecewise-linear RGBA (0–255, alpha 0–255) for a value. */
export function colorFor(spec: LayerSpec, value: number): [number, number, number, number] {
  const stops = spec.stops
  if (value <= stops[0][0]) return toBytes(stops[0][1], value < stops[0][0] ? 0 : 1)
  for (let i = 1; i < stops.length; i++) {
    const [v1, c1] = stops[i]
    if (value <= v1) {
      const [v0, c0] = stops[i - 1]
      const f = (value - v0) / (v1 - v0)
      return [
        Math.round(c0[0] + f * (c1[0] - c0[0])),
        Math.round(c0[1] + f * (c1[1] - c0[1])),
        Math.round(c0[2] + f * (c1[2] - c0[2])),
        Math.round((c0[3] + f * (c1[3] - c0[3])) * 255),
      ]
    }
  }
  return toBytes(stops[stops.length - 1][1], 1)
}

function toBytes(c: Stop[1], alphaFactor: number): [number, number, number, number] {
  return [c[0], c[1], c[2], Math.round(c[3] * 255 * alphaFactor)]
}

export function cssGradient(spec: LayerSpec): string {
  const parts = spec.stops.map(([v, c]) => {
    const pct = ((v - spec.stops[0][0]) / (spec.max - spec.stops[0][0])) * 100
    return `rgba(${c[0]},${c[1]},${c[2]},${Math.max(c[3], 0.15) + 0.25}) ${pct.toFixed(1)}%`
  })
  return `linear-gradient(90deg, ${parts.join(', ')})`
}

/**
 * Pre-computes RGBA frames (one pixel per grid cell) for a layer. Frames are tiny
 * (cols × rows ≈ 1–3 k pixels) so all 49 hours fit in well under a megabyte, and moving
 * the slider is a `putImageData`, a small upsampling blit and one texture upload.
 */
export class HeatmapFrames {
  private cache = new Map<string, ImageData>()
  private readonly data: HeatmapResponse

  constructor(data: HeatmapResponse) {
    this.data = data
  }

  get hours() {
    return this.data.hours.length
  }

  frame(layer: HeatmapLayerKey, hour: number): ImageData {
    const key = `${layer}:${hour}`
    const hit = this.cache.get(key)
    if (hit) return hit
    const { cols, rows, cells, layers } = this.data
    const { scale, values } = layers[layer]
    const spec = HEATMAP_LAYERS[layer]
    const pixels = new Uint8ClampedArray(cols * rows * 4)
    const n = cells.length
    const base = hour * n
    for (let i = 0; i < n; i++) {
      const [r, g, b, a] = colorFor(spec, values[base + i] / scale)
      const p = cells[i] * 4
      pixels[p] = r
      pixels[p + 1] = g
      pixels[p + 2] = b
      pixels[p + 3] = a
    }
    const image = new ImageData(pixels, cols, rows)
    this.cache.set(key, image)
    return image
  }
}
