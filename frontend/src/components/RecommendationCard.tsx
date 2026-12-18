import ShieldOutlined from '@mui/icons-material/ShieldOutlined'
import WarningAmberRounded from '@mui/icons-material/WarningAmberRounded'
import Alert from '@mui/material/Alert'
import AlertTitle from '@mui/material/AlertTitle'
import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import type { PlanResponse } from '../api/types'
import { routeColor } from '../domain/risk'

const CRITERIA = [
  ['no_travel_miles', 'No Travel miles'],
  ['severe_miles', 'Severe miles'],
  ['high_miles', 'High miles'],
  ['avg_risk', 'Average risk'],
  ['duration', 'Travel time'],
] as const

export function RecommendationCard({ plan }: { plan: PlanResponse }) {
  const rec = plan.recommendation
  const blocked = rec.all_routes_blocked
  const winner = plan.routes.find((r) => r.id === rec.route_id)!
  return (
    <Alert
      severity={blocked ? 'error' : 'success'}
      icon={blocked ? <WarningAmberRounded /> : <ShieldOutlined />}
      sx={{ '& .MuiAlert-message': { width: '100%' } }}
    >
      <AlertTitle sx={{ fontWeight: 700, mb: 0.25 }}>
        {blocked ? 'No safe route right now' : 'Recommended: '}
        {!blocked && (
          <Box component="span" sx={{ color: routeColor(winner.id) }}>
            Route {winner.id}
            {winner.via.length ? ` (via ${winner.via[0]})` : ''}
          </Box>
        )}
      </AlertTitle>
      <Typography variant="body2">{rec.headline}</Typography>
      {rec.comparisons.length > 1 && (
        <Box component="ul" sx={{ m: 0, mt: 0.5, pl: 2.25 }}>
          {rec.comparisons.map((c) => (
            <Typography component="li" variant="caption" key={c.route_id}>
              vs Route {c.route_id}: {c.message}
            </Typography>
          ))}
        </Box>
      )}
      <Typography
        variant="caption"
        color="text.secondary"
        component="div"
        sx={{ mt: 0.75, lineHeight: 1.35 }}
      >
        Ranked by{' '}
        {CRITERIA.map(([key, label], i) => (
          <Box
            component="span"
            key={key}
            sx={{ fontWeight: key === rec.deciding_criterion ? 700 : 400, color: key === rec.deciding_criterion ? 'text.primary' : undefined }}
          >
            {i ? ' → ' : ''}
            {label}
          </Box>
        ))}
      </Typography>
    </Alert>
  )
}
