import Pause from '@mui/icons-material/Pause'
import PlayArrow from '@mui/icons-material/PlayArrow'
import Visibility from '@mui/icons-material/Visibility'
import VisibilityOff from '@mui/icons-material/VisibilityOff'
import Box from '@mui/material/Box'
import CircularProgress from '@mui/material/CircularProgress'
import IconButton from '@mui/material/IconButton'
import Paper from '@mui/material/Paper'
import Slider from '@mui/material/Slider'
import Stack from '@mui/material/Stack'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import { useEffect, useMemo } from 'react'
import { useHeatmap } from '../api/queries'
import type { HeatmapLayerKey } from '../api/types'
import { fmtClock } from '../domain/format'
import { decodePolyline, truckAt } from '../domain/geo'
import { cssGradient, HEATMAP_LAYERS } from '../domain/heatmap'
import { routeColor } from '../domain/risk'
import { MAX_HOUR, selectedRoute, timelineStart, useUi } from '../state/store'

const HOURS_PER_SECOND = 4 // playback speed: 48 h in 12 s
const MARKS = [0, 12, 24, 36, 48].map((v) => ({ value: v, label: `+${v}h` }))

export function TimelineControl() {
  const plan = useUi((s) => s.plan)
  const hour = useUi((s) => s.hour)
  const playing = useUi((s) => s.playing)
  const layer = useUi((s) => s.heatmapLayer)
  const visible = useUi((s) => s.heatmapVisible)
  const route = useUi(selectedRoute)
  const { setHour, setPlaying, setHeatmapLayer, setHeatmapVisible } = useUi.getState()
  const heatmap = useHeatmap(plan)
  usePlayback(playing)

  const coords = useMemo(() => (route ? decodePolyline(route.geometry) : null), [route])
  if (!plan) return null

  const start = timelineStart(plan)
  const at = start + hour * 3_600_000
  const truck =
    route && coords
      ? truckAt(
          coords,
          route.vertex_offsets_s,
          route.vertex_miles,
          (at - new Date(plan.meta.departure_time).getTime()) / 1000,
        )
      : null
  const spec = HEATMAP_LAYERS[layer]

  return (
    <Paper
      elevation={3}
      sx={{
        position: 'absolute',
        left: { xs: 8, md: 16 },
        right: { xs: 8, md: 16 },
        bottom: { xs: 30, md: 28 },
        mx: 'auto',
        maxWidth: 860,
        px: { xs: 1.25, md: 2 },
        pt: { xs: 0.75, md: 1.25 },
        pb: 0.5,
        borderRadius: 3,
        bgcolor: 'rgba(255,255,255,0.96)',
        backdropFilter: 'blur(6px)',
      }}
    >
      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}>
        <IconButton
          onClick={() => {
            if (!playing && hour >= MAX_HOUR) setHour(0)
            setPlaying(!playing)
          }}
          color="primary"
          aria-label={playing ? 'Pause forecast animation' : 'Play forecast animation'}
          sx={{ bgcolor: 'primary.main', color: '#fff', '&:hover': { bgcolor: 'primary.dark' } }}
          size="small"
        >
          {playing ? <Pause /> : <PlayArrow />}
        </IconButton>
        <Box sx={{ minWidth: 132 }}>
          <Typography variant="subtitle2" sx={{ lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' }}>
            {fmtClock(at)}
          </Typography>
          <Typography variant="caption" color="text.secondary" sx={{ fontVariantNumeric: 'tabular-nums' }}>
            Forecast T+{hour.toFixed(hour % 1 ? 1 : 0)}h
          </Typography>
        </Box>
        {truck && route && (
          <Stack
            direction="row"
            spacing={0.75}
            sx={{ alignItems: 'center', minWidth: 0, display: { xs: 'none', sm: 'flex' } }}
          >
            <Box sx={{ width: 10, height: 10, borderRadius: '50%', bgcolor: routeColor(route.id) }} />
            <Typography variant="caption" noWrap sx={{ fontVariantNumeric: 'tabular-nums' }}>
              Route {route.id}: {truckLabel(truck.status, truck.mile)}
            </Typography>
          </Stack>
        )}
        <Box sx={{ flex: 1 }} />
        <ToggleButtonGroup
          size="small"
          exclusive
          value={layer}
          onChange={(_, v: HeatmapLayerKey | null) => v && setHeatmapLayer(v)}
          aria-label="Heatmap layer"
        >
          {(Object.keys(HEATMAP_LAYERS) as HeatmapLayerKey[]).map((k) => (
            <ToggleButton key={k} value={k} sx={{ px: 1.25, py: 0.25 }}>
              {HEATMAP_LAYERS[k].label}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        <Tooltip title={visible ? 'Hide heatmap' : 'Show heatmap'}>
          <IconButton size="small" onClick={() => setHeatmapVisible(!visible)} aria-label="Toggle heatmap">
            {visible ? <Visibility fontSize="small" /> : <VisibilityOff fontSize="small" />}
          </IconButton>
        </Tooltip>
      </Stack>

      <Box sx={{ px: 1 }}>
        <Slider
          value={hour}
          min={0}
          max={MAX_HOUR}
          step={0.25}
          marks={MARKS}
          onChange={(_, v) => {
            setPlaying(false)
            setHour(v as number)
          }}
          valueLabelDisplay="auto"
          valueLabelFormat={(v) => fmtClock(start + v * 3_600_000)}
          aria-label="Forecast hour"
          sx={{ py: 1.25, '& .MuiSlider-markLabel': { fontSize: 11, top: 26 } }}
        />
      </Box>

      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center', pb: 0.75 }}>
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ whiteSpace: 'nowrap', display: { xs: 'none', sm: 'block' } }}
        >
          {spec.label} ({spec.unit})
        </Typography>
        <Box sx={{ position: 'relative', flex: 1, minWidth: 120 }}>
          <Box sx={{ height: 8, borderRadius: 4, background: cssGradient(spec) }} />
          <Box sx={{ position: 'relative', height: 14 }}>
            {spec.ticks.map((t) => (
              <Typography
                key={t.value}
                variant="caption"
                sx={{
                  position: 'absolute',
                  left: `${((t.value - spec.stops[0][0]) / (spec.max - spec.stops[0][0])) * 100}%`,
                  transform: 'translateX(-50%)',
                  fontSize: 10,
                  color: 'text.secondary',
                }}
              >
                {t.label}
              </Typography>
            ))}
          </Box>
        </Box>
        {heatmap.isFetching && (
          <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center' }}>
            <CircularProgress size={12} />
            <Typography variant="caption" color="text.secondary">
              Loading corridor forecast…
            </Typography>
          </Stack>
        )}
        {heatmap.isError && (
          <Typography variant="caption" color="error">
            Heatmap unavailable
          </Typography>
        )}
      </Stack>
    </Paper>
  )
}

function truckLabel(status: string, mile: number) {
  const m = `mile ${Math.round(mile)}`
  switch (status) {
    case 'waiting':
      return 'not departed'
    case 'arrived':
      return 'arrived'
    case 'resting':
      return `${m} · HOS stop`
    default:
      return `${m} · driving`
  }
}

/** Advances the slider with requestAnimationFrame while playing. */
function usePlayback(playing: boolean) {
  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let raf = requestAnimationFrame(function tick(now) {
      const { hour, setHour, setPlaying } = useUi.getState()
      const next = hour + ((now - last) / 1000) * HOURS_PER_SECOND
      last = now
      if (next >= MAX_HOUR) {
        setHour(MAX_HOUR)
        setPlaying(false)
        return
      }
      setHour(next)
      raf = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(raf)
  }, [playing])
}
