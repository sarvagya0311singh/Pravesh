import { dateStubParts } from '@/lib/datetime'
import { cn } from '@/lib/utils'

/**
 * The tear-off calendar ticket (DESIGN.md "Date stub"): gold month band, Playfair day,
 * weekday. Decorative: the full date is always written out next to it for screen readers.
 */
export function DateStub({
  utc,
  timeZone,
  className,
}: {
  utc: string
  timeZone: string
  className?: string
}) {
  const { month, day, weekday } = dateStubParts(utc, timeZone)
  return (
    <div
      aria-hidden
      className={cn(
        'w-16 shrink-0 overflow-hidden rounded-lg border border-border bg-card text-center',
        className,
      )}
    >
      <div className="h-[22px] bg-gold text-[13px] leading-[22px] font-semibold text-on-gold">
        {month}
      </div>
      <div className="pt-2 font-display text-[28px] leading-none font-bold text-foreground">
        {day}
      </div>
      <div className="pt-1 pb-2 text-xs leading-[1.35] font-medium text-muted-foreground">
        {weekday}
      </div>
    </div>
  )
}
