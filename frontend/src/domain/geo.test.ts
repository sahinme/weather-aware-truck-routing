import { describe, expect, it } from 'vitest'
import type { Checkpoint, RiskKey, RouteOption } from '../api/types'
import { bisectRight, boundsOf, decodePolyline, riskSegments, truckAt, type LngLat } from './geo'

describe('decodePolyline', () => {
  it('decodes the reference polyline into [lng, lat] pairs', () => {
    // Example from Google's polyline algorithm documentation (precision 5).
    const pts = decodePolyline('_p~iF~ps|U_ulLnnqC_mqNvxq`@', 5)
    expect(pts).toEqual([
      [-120.2, 38.5],
      [-120.95, 40.7],
      [-126.453, 43.252],
    ])
  })

  it('returns an empty list for an empty string', () => {
    expect(decodePolyline('')).toEqual([])
  })
})

describe('bisectRight', () => {
  it('returns the last index whose value is <= x', () => {
    const arr = [0, 10, 10, 20]
    expect(bisectRight(arr, -1)).toBe(-1)
    expect(bisectRight(arr, 0)).toBe(0)
    expect(bisectRight(arr, 10)).toBe(2)
    expect(bisectRight(arr, 15)).toBe(2)
    expect(bisectRight(arr, 99)).toBe(3)
  })
})

describe('truckAt', () => {
  // 0 → 100 mi in 2 h, a 1 h rest at mile 100 (two vertices, same mile), then 100 → 150 in 1 h.
  const coords: LngLat[] = [
    [0, 0],
    [1, 0],
    [1, 0],
    [1.5, 0],
  ]
  const offsets = [0, 7200, 10800, 14400]
  const miles = [0, 100, 100, 150]

  it('waits before departure and arrives after the last vertex', () => {
    expect(truckAt(coords, offsets, miles, -60).status).toBe('waiting')
    const done = truckAt(coords, offsets, miles, 20_000)
    expect(done.status).toBe('arrived')
    expect(done.mile).toBe(150)
  })

  it('interpolates position and mile while driving', () => {
    const s = truckAt(coords, offsets, miles, 3600)
    expect(s.status).toBe('driving')
    expect(s.mile).toBeCloseTo(50)
    expect(s.position[0]).toBeCloseTo(0.5)
  })

  it('holds position during an HOS stop', () => {
    const s = truckAt(coords, offsets, miles, 9000)
    expect(s.status).toBe('resting')
    expect(s.mile).toBe(100)
    expect(s.position).toEqual([1, 0])
  })

  it('resumes driving after the stop', () => {
    const s = truckAt(coords, offsets, miles, 12_600)
    expect(s.status).toBe('driving')
    expect(s.mile).toBeCloseTo(125)
  })
})

function checkpoint(index: number, level: RiskKey, covers: [number, number]): Checkpoint {
  return { index, risk: { level }, covers_mi: covers } as unknown as Checkpoint
}

describe('riskSegments', () => {
  const coords: LngLat[] = [
    [0, 0],
    [1, 0],
    [2, 0],
    [3, 0],
  ]
  const route = {
    vertex_miles: [0, 10, 20, 30],
    checkpoints: [
      checkpoint(0, 'low', [0, 5]),
      checkpoint(1, 'low', [5, 15]),
      checkpoint(2, 'high', [15, 25]),
      checkpoint(3, 'low', [25, 30]),
    ],
  } as unknown as RouteOption

  it('merges equal neighbours and cuts the line at coverage boundaries', () => {
    const segs = riskSegments(route, coords)
    expect(segs.map((s) => s.level)).toEqual(['low', 'high', 'low'])
    expect(segs[0].coords).toEqual([
      [0, 0],
      [1, 0],
      [1.5, 0],
    ])
    expect(segs[1].coords).toEqual([
      [1.5, 0],
      [2, 0],
      [2.5, 0],
    ])
    expect(segs[2].coords).toEqual([
      [2.5, 0],
      [3, 0],
    ])
  })

  it('covers the whole route without gaps', () => {
    const segs = riskSegments(route, coords)
    for (let i = 1; i < segs.length; i++) {
      expect(segs[i].coords[0]).toEqual(segs[i - 1].coords.at(-1))
    }
  })
})

describe('boundsOf', () => {
  it('returns the south-west and north-east corners', () => {
    expect(
      boundsOf([
        [
          [-90, 40],
          [-100, 42],
        ],
        [[-95, 38]],
      ]),
    ).toEqual([
      [-100, 38],
      [-90, 42],
    ])
  })
})
