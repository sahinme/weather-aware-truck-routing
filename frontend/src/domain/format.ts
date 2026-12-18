import dayjs from 'dayjs'

export const fmtMiles = (mi: number) =>
  `${mi >= 100 ? Math.round(mi).toLocaleString() : mi.toFixed(1)} mi`

export function fmtDuration(seconds: number): string {
  const totalMin = Math.round(seconds / 60)
  const d = Math.floor(totalMin / 1440)
  const h = Math.floor((totalMin % 1440) / 60)
  const m = totalMin % 60
  if (d > 0) return `${d}d ${h}h${m ? ` ${m}m` : ''}`
  if (h > 0) return `${h}h${m ? ` ${String(m).padStart(2, '0')}m` : ''}`
  return `${m}m`
}

/** "Thu 14:05" — trips span days, so the weekday matters more than the date. */
export const fmtClock = (iso: string | number) => dayjs(iso).format('ddd HH:mm')
export const fmtDateTime = (iso: string | number) => dayjs(iso).format('ddd MMM D, HH:mm')

export const fmtWind = (mph: number) => `${Math.round(mph)} mph`
export const fmtRate = (inHr: number) => `${inHr.toFixed(2)} in/hr`
export const fmtLoad = (lb: number) => `${Math.round(lb).toLocaleString()} lb`

export const tzAbbrev = () =>
  new Intl.DateTimeFormat('en-US', { timeZoneName: 'short' })
    .formatToParts(new Date())
    .find((p) => p.type === 'timeZoneName')?.value ?? ''

/** WMO weather interpretation codes, condensed. */
export function weatherLabel(code: number | null): string {
  if (code == null) return '—'
  if (code === 0) return 'Clear'
  if (code <= 2) return 'Partly cloudy'
  if (code === 3) return 'Overcast'
  if (code <= 48) return 'Fog'
  if (code <= 57) return 'Drizzle'
  if (code <= 67) return code >= 66 ? 'Freezing rain' : 'Rain'
  if (code <= 77) return 'Snow'
  if (code <= 82) return 'Rain showers'
  if (code <= 86) return 'Snow showers'
  return 'Thunderstorm'
}
