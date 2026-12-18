import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, type ApiError } from './client'
import type { PlanRequest, PlanResponse } from './types'

export function usePlanTrip() {
  return useMutation<PlanResponse, ApiError, PlanRequest>({ mutationFn: api.plan })
}

/** Corridor heatmap for a plan; fetched after the routes so they render first. */
export function useHeatmap(plan: PlanResponse | null) {
  return useQuery({
    queryKey: ['heatmap', plan?.meta.generated_at, plan?.corridor],
    queryFn: () =>
      api.heatmap({
        corridor: plan!.corridor,
        departure_time: plan!.meta.departure_time,
        load_weight_lb: plan!.meta.load_weight_lb,
      }),
    enabled: !!plan,
    staleTime: 15 * 60_000,
    retry: 1,
  })
}

export function useGeocode(query: string) {
  const debounced = useDebounced(query.trim(), 250)
  return useQuery({
    queryKey: ['geocode', debounced.toLowerCase()],
    queryFn: ({ signal }) => api.geocode(debounced, signal),
    enabled: debounced.length >= 2,
    staleTime: 60 * 60_000,
    placeholderData: keepPreviousData,
  })
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms)
    return () => clearTimeout(id)
  }, [value, ms])
  return v
}
