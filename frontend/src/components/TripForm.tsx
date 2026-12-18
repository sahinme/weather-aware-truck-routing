import SwapVert from '@mui/icons-material/SwapVert'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import FormControlLabel from '@mui/material/FormControlLabel'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import Stack from '@mui/material/Stack'
import Switch from '@mui/material/Switch'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import { DateTimePicker } from '@mui/x-date-pickers/DateTimePicker'
import dayjs, { type Dayjs } from 'dayjs'
import { useState } from 'react'
import type { ApiError } from '../api/client'
import type { Place, PlanRequest, SampleInterval } from '../api/types'
import { PlaceAutocomplete } from './PlaceAutocomplete'

const EXAMPLES: Array<{ label: string; origin: Place; destination: Place }> = [
  {
    label: 'Chicago → Denver',
    origin: { label: 'Chicago, Illinois, US', lat: 41.8755, lon: -87.6244 },
    destination: { label: 'Denver, Colorado, US', lat: 39.7392, lon: -104.9849 },
  },
  {
    label: 'Dallas → Atlanta',
    origin: { label: 'Dallas, Texas, US', lat: 32.7763, lon: -96.7969 },
    destination: { label: 'Atlanta, Georgia, US', lat: 33.749, lon: -84.388 },
  },
  {
    label: 'Seattle → Salt Lake City',
    origin: { label: 'Seattle, Washington, US', lat: 47.6038, lon: -122.3301 },
    destination: { label: 'Salt Lake City, Utah, US', lat: 40.7596, lon: -111.8868 },
  },
]

const nextHalfHour = () => {
  const t = dayjs().add(30, 'minute')
  return t.minute(t.minute() < 30 ? 30 : 0).add(t.minute() < 30 ? 0 : 1, 'hour').second(0)
}

interface Props {
  onSubmit: (req: PlanRequest) => void
  loading: boolean
  error: ApiError | null
}

export function TripForm({ onSubmit, loading, error }: Props) {
  const [origin, setOrigin] = useState<Place | null>(EXAMPLES[0].origin)
  const [destination, setDestination] = useState<Place | null>(EXAMPLES[0].destination)
  const [departure, setDeparture] = useState<Dayjs | null>(nextHalfHour)
  const [load, setLoad] = useState('42000')
  const [interval, setInterval] = useState<SampleInterval>(25)
  const [hos, setHos] = useState(true)
  const [touched, setTouched] = useState(false)
  // Remount the place inputs when an example or swap replaces their values.
  const [formKey, setFormKey] = useState(0)

  const loadNum = Number(load)
  const localErrors: Record<string, string> = {}
  if (!origin) localErrors.origin = 'Choose a starting point'
  if (!destination) localErrors.destination = 'Choose a destination'
  if (!departure || !departure.isValid()) localErrors.departure_time = 'Enter a departure time'
  else if (departure.isBefore(dayjs().subtract(1, 'hour')))
    localErrors.departure_time = 'Departure is in the past'
  else if (departure.isAfter(dayjs().add(7, 'day')))
    localErrors.departure_time = 'Forecasts are available up to 7 days ahead'
  if (load === '' || !Number.isFinite(loadNum) || loadNum < 0 || loadNum > 80000)
    localErrors.load_weight_lb = 'Enter 0–80,000 lb'

  const serverErrors = error?.fields ?? {}
  const fieldError = (key: string) =>
    (touched && localErrors[key]) || serverErrors[key] || serverErrors[`${key}.lat`] || undefined

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    setTouched(true)
    if (Object.keys(localErrors).length) return
    onSubmit({
      origin: origin!,
      destination: destination!,
      departure_time: departure!.toISOString(),
      load_weight_lb: loadNum,
      sample_interval_mi: interval,
      apply_hos: hos,
    })
  }

  const applyExample = (ex: (typeof EXAMPLES)[number]) => {
    setOrigin(ex.origin)
    setDestination(ex.destination)
    setFormKey((k) => k + 1)
  }

  const swap = () => {
    setOrigin(destination)
    setDestination(origin)
    setFormKey((k) => k + 1)
  }

  return (
    <Box component="form" onSubmit={submit} noValidate>
      <Stack spacing={1.75}>
        <Box sx={{ position: 'relative' }} key={formKey}>
          <Stack spacing={1.5} sx={{ pr: 5 }}>
            <PlaceAutocomplete
              label="Origin"
              marker="A"
              value={origin}
              onChange={setOrigin}
              error={fieldError('origin')}
            />
            <PlaceAutocomplete
              label="Destination"
              marker="B"
              value={destination}
              onChange={setDestination}
              error={fieldError('destination')}
            />
          </Stack>
          <Tooltip title="Swap origin and destination">
            <IconButton
              onClick={swap}
              size="small"
              aria-label="Swap origin and destination"
              sx={{ position: 'absolute', right: 0, top: '50%', transform: 'translateY(-50%)' }}
            >
              <SwapVert />
            </IconButton>
          </Tooltip>
        </Box>

        <Stack direction="row" spacing={0.75} sx={{ flexWrap: 'wrap', rowGap: 0.75 }}>
          {EXAMPLES.map((ex) => (
            <Chip
              key={ex.label}
              label={ex.label}
              size="small"
              variant="outlined"
              onClick={() => applyExample(ex)}
            />
          ))}
        </Stack>

        <DateTimePicker
          label="Departure"
          value={departure}
          onChange={setDeparture}
          ampm={false}
          disablePast
          maxDateTime={dayjs().add(7, 'day')}
          slotProps={{
            textField: {
              size: 'small',
              fullWidth: true,
              error: !!fieldError('departure_time'),
              helperText: fieldError('departure_time'),
            },
          }}
        />

        <TextField
          label="Load weight"
          value={load}
          onChange={(e) => setLoad(e.target.value.replace(/[^\d.]/g, ''))}
          error={!!fieldError('load_weight_lb')}
          helperText={
            fieldError('load_weight_lb') ??
            'Cargo only. Wind rules tighten above 30,000 and 40,000 lb.'
          }
          slotProps={{
            htmlInput: { inputMode: 'numeric', 'aria-label': 'Load weight in pounds' },
            input: { endAdornment: <InputAdornment position="end">lb</InputAdornment> },
          }}
        />

        <Box>
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mb: 0.5 }}>
            Weather checkpoint every
          </Typography>
          <ToggleButtonGroup
            value={interval}
            exclusive
            fullWidth
            size="small"
            color="primary"
            onChange={(_, v: SampleInterval | null) => v && setInterval(v)}
            aria-label="Weather sampling interval"
          >
            {[10, 25, 50].map((v) => (
              <ToggleButton key={v} value={v}>
                {v} mi
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </Box>

        <Tooltip
          placement="right"
          title="Adds the FMCSA 30-minute break after 8 h of driving and a 10-hour rest after 11 h, so ETAs on multi-day trips (and the weather read at them) are realistic."
        >
          <FormControlLabel
            control={<Switch checked={hos} onChange={(e) => setHos(e.target.checked)} />}
            label={<Typography variant="body2">Hours-of-Service rest stops in ETAs</Typography>}
          />
        </Tooltip>

        {error && !Object.keys(serverErrors).length && (
          <Alert severity="error" variant="outlined">
            {error.message}
          </Alert>
        )}

        <Button type="submit" variant="contained" size="large" loading={loading}>
          Find safest route
        </Button>
      </Stack>
    </Box>
  )
}
