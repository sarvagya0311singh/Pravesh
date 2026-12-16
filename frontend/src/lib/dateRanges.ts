/**
 * The Discover page's date filter: a few presets turned into from/to calendar dates
 * (YYYY-MM-DD, compared with each event's own local date by the API).
 */
import { isoDate } from '@/lib/datetime'

export type When = 'any' | 'today' | 'weekend' | 'week' | 'month'

export const WHEN_LABEL: Record<When, string> = {
  any: 'Any date',
  today: 'Today',
  weekend: 'This weekend',
  week: 'Next 7 days',
  month: 'This month',
}

function addDays(d: Date, days: number): Date {
  const copy = new Date(d)
  copy.setDate(copy.getDate() + days)
  return copy
}

export function dateRange(when: When, today: Date = new Date()): { from?: string; to?: string } {
  switch (when) {
    case 'today':
      return { from: isoDate(today), to: isoDate(today) }
    case 'weekend': {
      // Saturday and Sunday of this week; on a Sunday, just today.
      const day = today.getDay() // 0 = Sunday
      if (day === 0) return { from: isoDate(today), to: isoDate(today) }
      const saturday = day === 6 ? today : addDays(today, 6 - day)
      return { from: isoDate(saturday), to: isoDate(addDays(saturday, 1)) }
    }
    case 'week':
      return { from: isoDate(today), to: isoDate(addDays(today, 6)) }
    case 'month': {
      const last = new Date(today.getFullYear(), today.getMonth() + 1, 0)
      return { from: isoDate(today), to: isoDate(last) }
    }
    default:
      return {}
  }
}

export function parseWhen(value: string | null): When {
  return value && value in WHEN_LABEL ? (value as When) : 'any'
}
