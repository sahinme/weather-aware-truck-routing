import Box from '@mui/material/Box'
import Card from '@mui/material/Card'
import CardActionArea from '@mui/material/CardActionArea'
import Chip from '@mui/material/Chip'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { memo } from 'react'
import type { RouteOption } from '../api/types'
import { fmtClock, fmtDuration, fmtMiles } from '../domain/format'
import { RISK_META, routeColor } from '../domain/risk'
import { RiskMilesBar } from './RiskBar'

interface Props {
  route: RouteOption
  selected: boolean
  onSelect: (id: string) => void
  onHover: (id: string | null) => void
}

export const RouteCard = memo(function RouteCard({ route, selected, onSelect, onHover }: Props) {
  const miles = route.summary.miles_by_level
  const restS = route.trip_s - route.drive_s
  const worst = RISK_META[route.summary.max_level]
  return (
    <Card
      sx={{
        borderColor: selected ? routeColor(route.id) : undefined,
        borderWidth: selected ? 2 : 1,
        boxShadow: selected ? '0 4px 14px rgba(11, 61, 74, 0.12)' : 'none',
        transition: 'box-shadow 150ms, border-color 150ms',
      }}
    >
      <CardActionArea
        onClick={() => onSelect(route.id)}
        onMouseEnter={() => onHover(route.id)}
        onMouseLeave={() => onHover(null)}
        aria-pressed={selected}
        sx={{ p: 1.5, pt: 1.25 }}
      >
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mb: 1 }}>
          <Box
            sx={{
              width: 24,
              height: 24,
              borderRadius: 1,
              bgcolor: routeColor(route.id),
              color: '#fff',
              display: 'grid',
              placeItems: 'center',
              fontWeight: 700,
              fontSize: 13,
              flexShrink: 0,
            }}
          >
            {route.id}
          </Box>
          <Typography variant="subtitle2" noWrap sx={{ flex: 1, minWidth: 0 }}>
            {route.via.length ? `via ${route.via.join(', ')}` : `Route ${route.id}`}
          </Typography>
          {route.recommended && <Chip label="Recommended" color="success" size="small" />}
        </Stack>

        <Stack direction="row" spacing={2} sx={{ mb: 1.25 }}>
          <Metric label="Distance" value={fmtMiles(route.distance_mi)} />
          <Metric label="Drive" value={fmtDuration(route.drive_s)} />
          <Metric
            label="Arrive"
            value={fmtClock(route.arrival)}
            hint={restS > 60 ? `incl. ${fmtDuration(restS)} rest` : undefined}
          />
        </Stack>

        <RiskMilesBar route={route} />
        <Stack direction="row" spacing={1.5} sx={{ mt: 0.75, alignItems: 'center' }}>
          <RiskCount color={RISK_META.severe.color} label="Severe+" miles={miles.severe + miles.no_travel} />
          <RiskCount color={RISK_META.high.color} label="High" miles={miles.high} />
          <Typography variant="caption" color="text.secondary" sx={{ ml: 'auto !important' }}>
            avg {route.summary.avg_risk.toFixed(2)} · worst{' '}
            <Box component="span" sx={{ color: worst.color === RISK_META.low.color ? 'text.secondary' : worst.color, fontWeight: 700 }}>
              {worst.label}
            </Box>
          </Typography>
        </Stack>
      </CardActionArea>
    </Card>
  )
})

function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ lineHeight: 1.2 }}>
        {label}
      </Typography>
      <Typography variant="body2" sx={{ fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
        {value}
      </Typography>
      {hint && (
        <Typography variant="caption" color="text.secondary" component="div" sx={{ lineHeight: 1.1 }}>
          {hint}
        </Typography>
      )}
    </Box>
  )
}

function RiskCount({ color, label, miles }: { color: string; label: string; miles: number }) {
  return (
    <Stack direction="row" spacing={0.5} sx={{ alignItems: 'center' }}>
      <Box sx={{ width: 8, height: 8, borderRadius: '50%', bgcolor: color }} />
      <Typography variant="caption" sx={{ fontVariantNumeric: 'tabular-nums' }}>
        {label} <b>{Math.round(miles)}</b> mi
      </Typography>
    </Stack>
  )
}
