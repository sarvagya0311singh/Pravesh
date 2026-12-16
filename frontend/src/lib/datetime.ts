/**
 * Event times. The API returns the UTC instant plus the event's time zone (D-026); we always
 * show the event's own local time and name the zone ("8:00 PM IST").
 */

/** "Sun, 20 Dec 2026 · 8:00 PM IST" for an instant shown in `timeZone`. */
export function formatEventDateTime(utc: string, timeZone: string): string {
  const parts = new Intl.DateTimeFormat('en-IN', {
    timeZone,
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZoneName: 'short',
  }).formatToParts(new Date(utc))
  // Built from parts so punctuation and spaces are the same in every browser.
  const p = Object.fromEntries(parts.map((part) => [part.type, part.value]))
  const period = (p.dayPeriod ?? '').toUpperCase()
  return `${p.weekday}, ${p.day} ${p.month} ${p.year} · ${p.hour}:${p.minute} ${period} ${p.timeZoneName}`
}

/** API local time "2026-12-20T20:00:00" -> datetime-local input value "2026-12-20T20:00". */
export function toInputValue(local: string | null | undefined): string {
  return local ? local.slice(0, 16) : ''
}

/** Every IANA time zone the browser knows, with Asia/Kolkata first (the default). */
export function timeZoneOptions(current?: string): string[] {
  const all = typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : []
  const set = new Set(['Asia/Kolkata', ...(current ? [current] : []), ...all])
  return [...set]
}
