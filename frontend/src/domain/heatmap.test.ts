import { describe, expect, it } from 'vitest'
import { colorFor, cssGradient, HEATMAP_LAYERS } from './heatmap'

const rgb = (c: number[]) => c.slice(0, 3)

describe('colorFor', () => {
  it('puts each risk level exactly on its colour stop', () => {
    const risk = HEATMAP_LAYERS.risk
    risk.stops.forEach(([value, color]) => {
      expect(rgb(colorFor(risk, value))).toEqual(color.slice(0, 3))
    })
  })

  it('aligns factor ramps with the risk thresholds', () => {
    // Wind 35 mph is the High threshold and must render as the High colour.
    expect(rgb(colorFor(HEATMAP_LAYERS.wind, 35))).toEqual(rgb(colorFor(HEATMAP_LAYERS.risk, 2)))
    // Snow 2.0 in/hr is the Severe threshold.
    expect(rgb(colorFor(HEATMAP_LAYERS.snow, 2))).toEqual(rgb(colorFor(HEATMAP_LAYERS.risk, 3)))
    // Rain 1.0 in/hr is the start of the No Travel colour.
    expect(rgb(colorFor(HEATMAP_LAYERS.rain, 1))).toEqual(rgb(colorFor(HEATMAP_LAYERS.risk, 4)))
  })

  it('fades calm values to transparent', () => {
    expect(colorFor(HEATMAP_LAYERS.wind, 5)[3]).toBe(0)
    expect(colorFor(HEATMAP_LAYERS.rain, 0)[3]).toBe(0)
  })

  it('interpolates between stops and clamps beyond the last one', () => {
    const mid = colorFor(HEATMAP_LAYERS.risk, 2.5)
    const hi = colorFor(HEATMAP_LAYERS.risk, 2)
    const sev = colorFor(HEATMAP_LAYERS.risk, 3)
    for (let i = 0; i < 4; i++) {
      expect(mid[i]).toBeGreaterThanOrEqual(Math.min(hi[i], sev[i]))
      expect(mid[i]).toBeLessThanOrEqual(Math.max(hi[i], sev[i]))
    }
    expect(colorFor(HEATMAP_LAYERS.wind, 90)).toEqual(colorFor(HEATMAP_LAYERS.wind, 55))
  })
})

describe('cssGradient', () => {
  it('produces one colour stop per ramp stop', () => {
    const css = cssGradient(HEATMAP_LAYERS.snow)
    expect(css.startsWith('linear-gradient(90deg,')).toBe(true)
    expect(css.match(/rgba\(/g)).toHaveLength(HEATMAP_LAYERS.snow.stops.length)
  })
})
