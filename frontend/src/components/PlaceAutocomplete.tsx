import PlaceOutlined from '@mui/icons-material/PlaceOutlined'
import Autocomplete from '@mui/material/Autocomplete'
import Box from '@mui/material/Box'
import CircularProgress from '@mui/material/CircularProgress'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useState } from 'react'
import { useGeocode } from '../api/queries'
import type { Place } from '../api/types'

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  error?: string
  marker: 'A' | 'B'
}

export function PlaceAutocomplete({ label, value, onChange, error, marker }: Props) {
  const [input, setInput] = useState(value?.label ?? '')
  const { data = [], isFetching } = useGeocode(input === value?.label ? '' : input)
  const options = value && !data.some((o) => o.label === value.label) ? [value, ...data] : data

  return (
    <Autocomplete
      value={value}
      inputValue={input}
      options={options}
      filterOptions={(x) => x}
      getOptionLabel={(o) => o.label}
      isOptionEqualToValue={(a, b) => a.lat === b.lat && a.lon === b.lon}
      onInputChange={(_, v) => setInput(v)}
      onChange={(_, place) => onChange(place)}
      noOptionsText={input.trim().length < 2 ? 'Type a city or address' : 'No places found'}
      autoHighlight
      renderOption={({ key, ...props }, option) => (
        <Box component="li" key={key} {...props} sx={{ gap: 1.25 }}>
          <PlaceOutlined fontSize="small" color="action" />
          <Box sx={{ minWidth: 0 }}>
            <Typography variant="body2" noWrap>
              {option.label}
            </Typography>
            {option.kind && (
              <Typography variant="caption" color="text.secondary">
                {option.kind}
              </Typography>
            )}
          </Box>
        </Box>
      )}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          error={!!error}
          helperText={error}
          slotProps={{
            ...params.slotProps,
            input: {
              ...params.slotProps.input,
              startAdornment: (
                <Box
                  component="span"
                  sx={{
                    width: 22,
                    height: 22,
                    ml: 0.5,
                    borderRadius: '50%',
                    display: 'grid',
                    placeItems: 'center',
                    fontSize: 12,
                    fontWeight: 700,
                    color: '#fff',
                    flexShrink: 0,
                    bgcolor: marker === 'A' ? 'primary.main' : 'secondary.main',
                  }}
                >
                  {marker}
                </Box>
              ),
              endAdornment: (
                <>
                  {isFetching && <CircularProgress color="inherit" size={16} />}
                  {params.slotProps.input.endAdornment}
                </>
              ),
            },
          }}
        />
      )}
    />
  )
}
