import { timelineStart, useUi } from './store'

/** Focus a checkpoint and move the forecast slider to the truck's ETA there. */
export function focusCheckpointAtEta(routeId: string, index: number) {
  const state = useUi.getState()
  const plan = state.plan
  const cp = plan?.routes.find((r) => r.id === routeId)?.checkpoints[index]
  if (!plan || !cp) return
  state.focusCheckpoint(routeId, index)
  state.setPlaying(false)
  state.setHour((new Date(cp.eta).getTime() - timelineStart(plan)) / 3_600_000)
}
