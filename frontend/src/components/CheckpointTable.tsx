import Box from '@mui/material/Box'
import FormControlLabel from '@mui/material/FormControlLabel'
import Stack from '@mui/material/Stack'
import Switch from '@mui/material/Switch'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import { memo, useEffect, useMemo, useRef, useState } from 'react'
import type { Checkpoint, RouteOption } from '../api/types'
import { fmtClock, fmtDuration, tzAbbrev, weatherLabel } from '../domain/format'
import { RISK_META } from '../domain/risk'

interface Props {
  route: RouteOption
  focusedIndex: number | null
  onSelect: (index: number) => void
}

export const CheckpointTable = memo(function CheckpointTable({
  route,
  focusedIndex,
  onSelect,
}: Props) {
  const [elevatedOnly, setElevatedOnly] = useState(false)
  const rows = useMemo(
    () =>
      elevatedOnly
        ? route.checkpoints.filter((cp) => cp.risk.level !== 'low')
        : route.checkpoints,
    [route, elevatedOnly],
  )
  const focusedRef = useRef<HTMLTableRowElement>(null)
  useEffect(() => {
    focusedRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [focusedIndex])

  return (
    <Box>
      <Stack direction="row" sx={{ alignItems: 'center', mb: 0.5 }}>
        <Typography variant="overline" color="text.secondary" sx={{ flex: 1 }}>
          {route.checkpoints.length} checkpoints · times {tzAbbrev()}
        </Typography>
        <FormControlLabel
          sx={{ mr: 0 }}
          control={
            <Switch size="small" checked={elevatedOnly} onChange={(e) => setElevatedOnly(e.target.checked)} />
          }
          label={<Typography variant="caption">Elevated only</Typography>}
        />
      </Stack>
      <Box sx={{ maxHeight: 340, overflow: 'auto', border: 1, borderColor: 'divider', borderRadius: 1 }}>
        <Table size="small" stickyHeader aria-label="Weather checkpoints">
          <TableHead>
            <TableRow>
              <TableCell>Mile</TableCell>
              <TableCell>ETA</TableCell>
              <TableCell align="right">Wind</TableCell>
              <TableCell align="right">Rain</TableCell>
              <TableCell align="right">Snow</TableCell>
              <TableCell>Risk</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((cp) => (
              <Row
                key={cp.index}
                cp={cp}
                focused={cp.index === focusedIndex}
                rowRef={cp.index === focusedIndex ? focusedRef : undefined}
                onSelect={onSelect}
              />
            ))}
            {!rows.length && (
              <TableRow>
                <TableCell colSpan={6}>
                  <Typography variant="body2" color="text.secondary" sx={{ py: 1 }}>
                    Every checkpoint is Low risk.
                  </Typography>
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Box>
    </Box>
  )
})

function Row({
  cp,
  focused,
  rowRef,
  onSelect,
}: {
  cp: Checkpoint
  focused: boolean
  rowRef?: React.Ref<HTMLTableRowElement>
  onSelect: (index: number) => void
}) {
  const meta = RISK_META[cp.risk.level]
  const w = cp.weather
  const driverSx = (factor: 'wind' | 'rain' | 'snow') =>
    cp.risk.drivers.includes(factor) ? { fontWeight: 700, color: meta.color } : undefined
  return (
    <TableRow
      ref={rowRef}
      hover
      selected={focused}
      onClick={() => onSelect(cp.index)}
      sx={{ cursor: 'pointer', '& td': { fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' } }}
    >
      <TableCell>{Math.round(cp.mile)}</TableCell>
      <TableCell>
        <Tooltip title={`T+${fmtDuration(cp.eta_offset_s)} · ${weatherLabel(w.weather_code)}`}>
          <span>{fmtClock(cp.eta)}</span>
        </Tooltip>
      </TableCell>
      <TableCell align="right" sx={driverSx('wind')}>
        {Math.round(w.wind_mph)}
      </TableCell>
      <TableCell align="right" sx={driverSx('rain')}>
        {w.rain_in_hr.toFixed(2)}
      </TableCell>
      <TableCell align="right" sx={driverSx('snow')}>
        {w.snow_in_hr.toFixed(2)}
      </TableCell>
      <TableCell>
        <Tooltip title={cp.risk.reasons.join(' · ') || 'No hazardous conditions'}>
          <Box
            component="span"
            sx={{
              px: 0.75,
              py: 0.25,
              borderRadius: 0.75,
              fontSize: 11,
              fontWeight: 700,
              bgcolor: meta.color,
              color: meta.text,
            }}
          >
            {meta.label}
            {cp.risk.load_rule_applied ? ' ⚖' : ''}
          </Box>
        </Tooltip>
      </TableCell>
    </TableRow>
  )
}
