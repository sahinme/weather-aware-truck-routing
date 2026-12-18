import type { RiskKey } from '../api/types'

export const RISK_ORDER: RiskKey[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

export const RISK_META: Record<RiskKey, { label: string; color: string; text: string }> = {
  low: { label: 'Low', color: '#2e9e5b', text: '#fff' },
  moderate: { label: 'Moderate', color: '#e9b824', text: '#1d1d1d' },
  high: { label: 'High', color: '#f07b16', text: '#1d1d1d' },
  severe: { label: 'Severe', color: '#d7263d', text: '#fff' },
  no_travel: { label: 'No Travel', color: '#6b1d8f', text: '#fff' },
}

export const riskIndex = (key: RiskKey) => RISK_ORDER.indexOf(key)

/** Distinct, colour-blind-safe-ish hues for route identity (not risk). */
export const ROUTE_COLORS: Record<string, string> = {
  A: '#1f6feb',
  B: '#0d9488',
  C: '#9333ea',
  D: '#64748b',
  E: '#a16207',
}
export const routeColor = (id: string) => ROUTE_COLORS[id] ?? '#64748b'
