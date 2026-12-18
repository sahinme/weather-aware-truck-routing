import Box from '@mui/material/Box'
import Tooltip from '@mui/material/Tooltip'
import type { RiskKey, RouteOption } from '../api/types'
import { fmtMiles } from '../domain/format'
import { RISK_META, RISK_ORDER } from '../domain/risk'

/** Stacked bar of miles per risk level (the quantities the recommendation ranks on). */
export function RiskMilesBar({ route, height = 8 }: { route: RouteOption; height?: number }) {
  const miles = route.summary.miles_by_level
  const total = RISK_ORDER.reduce((sum, k) => sum + miles[k], 0) || 1
  return (
    <Box
      role="img"
      aria-label={RISK_ORDER.filter((k) => miles[k] > 0)
        .map((k) => `${RISK_META[k].label} ${fmtMiles(miles[k])}`)
        .join(', ')}
      sx={{ display: 'flex', height, borderRadius: height / 2, overflow: 'hidden', bgcolor: 'grey.200' }}
    >
      {RISK_ORDER.filter((k) => miles[k] > 0).map((k) => (
        <Tooltip key={k} title={`${RISK_META[k].label}: ${fmtMiles(miles[k])}`}>
          <Box sx={{ width: `${(miles[k] / total) * 100}%`, bgcolor: RISK_META[k].color }} />
        </Tooltip>
      ))}
    </Box>
  )
}

/**
 * Risk along the route: one cell per checkpoint, width proportional to the miles it
 * represents. Clicking a cell focuses that checkpoint on the map.
 */
export function RiskProfile({
  route,
  onSelect,
  focusedIndex,
}: {
  route: RouteOption
  onSelect: (index: number) => void
  focusedIndex: number | null
}) {
  const total = route.distance_mi || 1
  return (
    <Box sx={{ display: 'flex', height: 22, borderRadius: 1, overflow: 'hidden' }}>
      {route.checkpoints.map((cp) => {
        const width = ((cp.covers_mi[1] - cp.covers_mi[0]) / total) * 100
        const focused = cp.index === focusedIndex
        return (
          <Tooltip
            key={cp.index}
            title={`Mile ${Math.round(cp.mile)} · ${RISK_META[cp.risk.level].label}`}
            disableInteractive
          >
            <Box
              component="button"
              type="button"
              aria-label={`Checkpoint at mile ${Math.round(cp.mile)}, ${RISK_META[cp.risk.level].label} risk`}
              onClick={() => onSelect(cp.index)}
              sx={{
                width: `${width}%`,
                border: 0,
                p: 0,
                cursor: 'pointer',
                bgcolor: RISK_META[cp.risk.level as RiskKey].color,
                opacity: focusedIndex == null || focused ? 1 : 0.75,
                outline: focused ? '2px solid #0b2530' : 'none',
                outlineOffset: -2,
                transition: 'opacity 120ms',
                '&:hover': { opacity: 1, filter: 'brightness(1.08)' },
              }}
            />
          </Tooltip>
        )
      })}
    </Box>
  )
}
