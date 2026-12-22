import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { formatCount } from '@/lib/dashboard'

/** "2026-12-14" -> "14 Dec" (dates arrive already in the event's time zone). */
function dayLabel(iso: string, withWeekday = false): string {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'UTC',
    day: 'numeric',
    month: 'short',
    ...(withWeekday && { weekday: 'short' }),
  }).format(date)
}

const HEIGHT = 140
const MAX_BAR = 24

/**
 * Tickets sold per day: one series, so one colour (Chart Gold) and no legend. Bars grow from
 * one baseline with a 4px rounded top; hovering or focusing a bar shows its day and count.
 * The same numbers are one click away as a table (DESIGN.md, dataviz rules).
 */
export function SalesChart({
  days,
  timeZone,
}: {
  days: { date: string; tickets: number }[]
  timeZone: string
}) {
  const [asTable, setAsTable] = useState(false)
  const [active, setActive] = useState<number | null>(null)

  if (days.length === 0) {
    return <p className="text-sm text-muted-foreground">No tickets sold yet.</p>
  }
  const max = Math.max(1, ...days.map((d) => d.tickets))
  const best = days.reduce((a, b) => (b.tickets > a.tickets ? b : a))
  const summary = `${days.length} ${days.length === 1 ? 'day' : 'days'}, from ${dayLabel(days[0].date)} to ${dayLabel(days[days.length - 1].date)}. Busiest day: ${dayLabel(best.date)} with ${formatCount(best.tickets)}.`
  const shown = active === null ? null : days[active]

  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <p className="text-[13px] text-muted-foreground">
          Days in {timeZone.replace('_', ' ')} time
        </p>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setAsTable((v) => !v)}
          aria-pressed={asTable}
        >
          {asTable ? 'Show chart' : 'Show as table'}
        </Button>
      </div>
      {asTable ? (
        <div className="mt-2 max-h-72 overflow-y-auto">
          <table className="w-full text-[13px]">
            <caption className="sr-only">Tickets sold per day</caption>
            <thead>
              <tr className="border-b border-border text-left text-muted-foreground">
                <th scope="col" className="h-10 font-medium">
                  Day
                </th>
                <th scope="col" className="text-right font-medium">
                  Tickets
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {days.map((d) => (
                <tr key={d.date}>
                  <td className="h-10">{dayLabel(d.date, true)}</td>
                  <td className="text-right tabular-nums">{formatCount(d.tickets)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <figure className="mt-2">
          <div className="relative">
            {/* A labelled group, not role="img": an image hides its children, but each bar
                is a focusable button that must be announced (axe: nested-interactive). */}
            <div
              role="group"
              aria-label={`Tickets sold per day. ${summary}`}
              className="flex items-end gap-0.5 border-b border-border"
              style={{ height: HEIGHT }}
              onMouseLeave={() => setActive(null)}
            >
              {days.map((d, i) => (
                <button
                  key={d.date}
                  type="button"
                  aria-label={`${dayLabel(d.date, true)}: ${formatCount(d.tickets)} tickets`}
                  className="group flex h-full min-w-0 flex-1 items-end justify-center outline-none"
                  onMouseEnter={() => setActive(i)}
                  onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)}
                >
                  <span
                    className="block w-full rounded-t-[4px] bg-chart group-focus-visible:outline-2 group-focus-visible:outline-offset-2 group-focus-visible:outline-ring"
                    style={{
                      maxWidth: MAX_BAR,
                      height: d.tickets === 0 ? 0 : Math.max(2, (d.tickets / max) * HEIGHT),
                      opacity: active === null || active === i ? 1 : 0.55,
                    }}
                  />
                </button>
              ))}
            </div>
            {shown && (
              <div
                aria-hidden
                className="bg-raised pointer-events-none absolute top-0 right-0 rounded-md border border-border px-2.5 py-1.5 text-[13px]"
              >
                <span className="text-muted-foreground">{dayLabel(shown.date, true)}</span>{' '}
                <span className="font-semibold tabular-nums">{formatCount(shown.tickets)}</span>
              </div>
            )}
          </div>
          <figcaption className="mt-1.5 flex justify-between text-[12px] text-muted-foreground tabular-nums">
            <span>{dayLabel(days[0].date)}</span>
            <span>Peak {formatCount(max)} a day</span>
            <span>{days.length > 1 ? dayLabel(days[days.length - 1].date) : ''}</span>
          </figcaption>
        </figure>
      )}
    </div>
  )
}
