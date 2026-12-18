import type { ApiErrorBody, HeatmapResponse, Place, PlanRequest, PlanResponse } from './types'

const BASE = import.meta.env.VITE_API_BASE ?? ''

export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly fields: Record<string, string>

  constructor(status: number, body: ApiErrorBody | null) {
    super(body?.error.message ?? `Request failed (HTTP ${status})`)
    this.status = status
    this.code = body?.error.code ?? 'network_error'
    this.fields = flattenFieldErrors(body?.error.fields)
  }
}

/** {"origin": {"lat": ["..."]}} -> {"origin.lat": "..."} */
function flattenFieldErrors(fields: unknown, prefix = ''): Record<string, string> {
  if (!fields || typeof fields !== 'object') return {}
  const out: Record<string, string> = {}
  for (const [key, value] of Object.entries(fields)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (Array.isArray(value)) out[path] = String(value[0])
    else if (typeof value === 'string') out[path] = value
    else Object.assign(out, flattenFieldErrors(value, path))
  }
  return out
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiError(0, {
      error: { code: 'network_error', message: 'Cannot reach the server. Check your connection.' },
    })
  }
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiErrorBody | null
    throw new ApiError(res.status, body)
  }
  return (await res.json()) as T
}

export const api = {
  plan: (body: PlanRequest) =>
    request<PlanResponse>('/api/plan', { method: 'POST', body: JSON.stringify(body) }),

  heatmap: (body: { corridor: string[]; departure_time: string; load_weight_lb: number }) =>
    request<HeatmapResponse>('/api/heatmap', { method: 'POST', body: JSON.stringify(body) }),

  geocode: (q: string, signal?: AbortSignal) =>
    request<{ results: Place[] }>(`/api/geocode?q=${encodeURIComponent(q)}`, { signal }).then(
      (r) => r.results,
    ),
}
