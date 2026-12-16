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

function partsOf(utc: string, timeZone: string, options: Intl.DateTimeFormatOptions) {
  const parts = new Intl.DateTimeFormat('en-IN', { timeZone, ...options }).formatToParts(
    new Date(utc),
  )
  return Object.fromEntries(parts.map((part) => [part.type, part.value])) as Record<string, string>
}

/** "8:00 PM IST" (or without the zone). */
export function formatTime(utc: string, timeZone: string, withZone = true): string {
  const p = partsOf(utc, timeZone, {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    ...(withZone && { timeZoneName: 'short' }),
  })
  const time = `${p.hour}:${p.minute} ${(p.dayPeriod ?? '').toUpperCase()}`
  return withZone ? `${time} ${p.timeZoneName}` : time
}

/** "Sat, 24 Jan" in the event's zone, with the year only when it isn't this year. */
export function formatDay(utc: string, timeZone: string, now: Date = new Date()): string {
  const p = partsOf(utc, timeZone, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
  const thisYear = partsOf(now.toISOString(), timeZone, { year: 'numeric' }).year
  return `${p.weekday}, ${p.day} ${p.month}${p.year === thisYear ? '' : ` ${p.year}`}`
}

/** "Sat, 24 Jan · 8:00 PM IST" (D-031): the buyer-facing date and time. */
export function formatWhen(utc: string, timeZone: string, now: Date = new Date()): string {
  return `${formatDay(utc, timeZone, now)} · ${formatTime(utc, timeZone)}`
}

/** Month, day and weekday for the date stub, in the event's zone: Jan / 24 / Sat. */
export function dateStubParts(utc: string, timeZone: string) {
  const p = partsOf(utc, timeZone, { weekday: 'short', day: 'numeric', month: 'short' })
  return { month: p.month, day: p.day, weekday: p.weekday }
}

/** True when both instants fall on the same calendar day in `timeZone`. */
export function sameDay(a: string, b: string, timeZone: string): boolean {
  const day = (utc: string) =>
    new Intl.DateTimeFormat('en-CA', { timeZone, dateStyle: 'short' }).format(new Date(utc))
  return day(a) === day(b)
}

/** A calendar date as YYYY-MM-DD in the browser's zone (for the date filter). */
export function isoDate(d: Date): string {
  return new Intl.DateTimeFormat('en-CA', { dateStyle: 'short' }).format(d)
}
