import LocalShippingOutlined from '@mui/icons-material/LocalShippingOutlined'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Divider from '@mui/material/Divider'
import Paper from '@mui/material/Paper'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useCallback } from 'react'
import { usePlanTrip } from './api/queries'
import type { PlanRequest } from './api/types'
import { CheckpointTable } from './components/CheckpointTable'
import { MapView } from './components/map/MapView'
import { RecommendationCard } from './components/RecommendationCard'
import { RiskProfile } from './components/RiskBar'
import { RouteCard } from './components/RouteCard'
import { TimelineControl } from './components/TimelineControl'
import { TripForm } from './components/TripForm'
import { fmtClock, fmtDuration, fmtLoad } from './domain/format'
import { RISK_META, RISK_ORDER } from './domain/risk'
import { focusCheckpointAtEta } from './state/actions'
import { selectedRoute, useUi } from './state/store'

export default function App() {
  const planTrip = usePlanTrip()
  const plan = useUi((s) => s.plan)

  const onSubmit = useCallback(
    (req: PlanRequest) => planTrip.mutate(req, { onSuccess: (data) => useUi.getState().setPlan(data) }),
    [planTrip],
  )

  return (
    <Box
      sx={{
        height: '100dvh',
        display: 'grid',
        gridTemplateColumns: { xs: '1fr', md: '420px 1fr', xl: '460px 1fr' },
        gridTemplateRows: { xs: '58dvh 1fr', md: '1fr' },
        bgcolor: 'background.default',
      }}
    >
      <Box
        component="aside"
        sx={{
          order: { xs: 2, md: 1 },
          overflowY: 'auto',
          borderRight: { md: 1 },
          borderColor: { md: 'divider' },
          bgcolor: 'background.paper',
        }}
      >
        <Header />
        <Box sx={{ p: 2, pt: 1.5 }}>
          <TripForm
            onSubmit={onSubmit}
            loading={planTrip.isPending}
            error={planTrip.error ?? null}
          />
        </Box>
        <Divider />
        <Box sx={{ p: 2 }}>
          {planTrip.isPending && !plan ? <ResultsSkeleton /> : plan ? <Results /> : <EmptyHint />}
        </Box>
        <Footer />
      </Box>

      <Box component="main" sx={{ order: { xs: 1, md: 2 }, position: 'relative', minHeight: 0 }}>
        <MapView />
        <TimelineControl />
        {planTrip.isPending && plan && (
          <Paper
            elevation={2}
            sx={{ position: 'absolute', top: 12, left: '50%', transform: 'translateX(-50%)', px: 2, py: 0.75 }}
          >
            <Typography variant="body2">Re-planning…</Typography>
          </Paper>
        )}
      </Box>
    </Box>
  )
}

function Header() {
  return (
    <Stack
      direction="row"
      spacing={1.25}
      sx={{ alignItems: 'center', px: 2, py: 1.5, bgcolor: 'primary.dark', color: '#fff' }}
    >
      <LocalShippingOutlined />
      <Box>
        <Typography variant="h6" sx={{ fontSize: 17, lineHeight: 1.2 }}>
          Weather-Aware Truck Routing
        </Typography>
        <Typography variant="caption" sx={{ opacity: 0.8 }}>
          Safest route by weather at your ETA, load and travel time
        </Typography>
      </Box>
    </Stack>
  )
}

function Results() {
  const plan = useUi((s) => s.plan)!
  const selectedId = useUi((s) => s.selectedRouteId)
  const route = useUi(selectedRoute)
  const focused = useUi((s) => s.focusedCheckpoint)
  const { selectRoute, hoverRoute } = useUi.getState()
  const focusedIndex = focused && focused.routeId === route?.id ? focused.index : null
  const onSelectCheckpoint = useCallback(
    (index: number) => route && focusCheckpointAtEta(route.id, index),
    [route],
  )

  return (
    <Stack spacing={1.5}>
      <RecommendationCard plan={plan} />
      {plan.meta.notes.map((note) => (
        <Alert key={note} severity="info" variant="outlined" sx={{ py: 0 }}>
          {note}
        </Alert>
      ))}

      <Stack direction="row" sx={{ alignItems: 'baseline', justifyContent: 'space-between' }}>
        <Typography variant="overline" color="text.secondary">
          {plan.routes.length} route options
        </Typography>
        <Typography variant="caption" color="text.secondary">
          {fmtLoad(plan.meta.load_weight_lb)} · every {plan.meta.sample_interval_mi} mi
        </Typography>
      </Stack>
      {plan.routes.map((r) => (
        <RouteCard
          key={r.id}
          route={r}
          selected={r.id === selectedId}
          onSelect={selectRoute}
          onHover={hoverRoute}
        />
      ))}
      <RiskLegend />

      {route && (
        <Box>
          <Divider sx={{ my: 1 }} />
          <Typography variant="subtitle1" sx={{ mb: 0.75 }}>
            Route {route.id} risk profile
          </Typography>
          <RiskProfile route={route} onSelect={onSelectCheckpoint} focusedIndex={focusedIndex} />
          <Stack direction="row" sx={{ justifyContent: 'space-between', mt: 0.25, mb: 1.5 }}>
            <Typography variant="caption" color="text.secondary">
              Depart {fmtClock(route.departure)}
            </Typography>
            <Typography variant="caption" color="text.secondary">
              {Math.round(route.distance_mi)} mi · arrive {fmtClock(route.arrival)}
            </Typography>
          </Stack>
          {route.stops.length > 0 && (
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
              HOS stops:{' '}
              {route.stops
                .map((s) => `${s.kind === 'rest' ? '10 h rest' : '30 min break'} at mile ${Math.round(s.mile)} (${fmtClock(s.start)})`)
                .join(' · ')}
              . Driving {fmtDuration(route.drive_s)}, door to door {fmtDuration(route.trip_s)}.
            </Typography>
          )}
          <CheckpointTable route={route} focusedIndex={focusedIndex} onSelect={onSelectCheckpoint} />
        </Box>
      )}
    </Stack>
  )
}

function RiskLegend() {
  return (
    <Stack direction="row" spacing={1.25} sx={{ flexWrap: 'wrap', rowGap: 0.5 }}>
      {RISK_ORDER.map((k) => (
        <Stack key={k} direction="row" spacing={0.5} sx={{ alignItems: 'center' }}>
          <Box sx={{ width: 10, height: 10, borderRadius: 0.5, bgcolor: RISK_META[k].color }} />
          <Typography variant="caption" color="text.secondary">
            {RISK_META[k].label}
          </Typography>
        </Stack>
      ))}
    </Stack>
  )
}

function ResultsSkeleton() {
  return (
    <Stack spacing={1.5} aria-busy="true" aria-label="Planning routes">
      <Skeleton variant="rounded" height={86} />
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} variant="rounded" height={118} />
      ))}
      <Typography variant="caption" color="text.secondary">
        Routing, sampling checkpoints and fetching forecasts at each ETA…
      </Typography>
    </Stack>
  )
}

function EmptyHint() {
  return (
    <Stack spacing={1}>
      <Typography variant="subtitle2">How it works</Typography>
      {[
        'Three truck routes are generated between your points.',
        'Weather is sampled every 10/25/50 miles at the time the truck is expected there, including HOS rest stops.',
        'Each checkpoint is classified with the wind/rain/snow thresholds, tightened for heavy loads.',
        'The recommended route has the fewest Severe miles, then High miles, then the lowest average risk, then the shortest time.',
      ].map((t, i) => (
        <Stack key={t} direction="row" spacing={1}>
          <Typography variant="body2" color="primary" sx={{ fontWeight: 700 }}>
            {i + 1}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {t}
          </Typography>
        </Stack>
      ))}
    </Stack>
  )
}

function Footer() {
  return (
    <Typography
      variant="caption"
      color="text.secondary"
      component="footer"
      sx={{ display: 'block', px: 2, pb: 2, pt: 1, lineHeight: 1.5 }}
    >
      Routing: Valhalla (truck profile) / OSRM · Weather: Open-Meteo · Places: Photon · Map:
      OpenFreeMap, © OpenStreetMap contributors. Truck speed capped at 65 mph.
    </Typography>
  )
}
