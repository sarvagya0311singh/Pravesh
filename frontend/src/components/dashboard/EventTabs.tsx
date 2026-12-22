import { ScanLine } from 'lucide-react'
import { Link, NavLink } from 'react-router'

import { StatusChip } from '@/components/organiser/StatusChip'
import { buttonVariants } from '@/components/ui/button'
import { formatEventDateTime } from '@/lib/datetime'
import type { EventStatus } from '@/lib/events'
import { cn } from '@/lib/utils'

/** The header of an event's organiser pages: its name, then Dashboard · Attendees · Edit. */
export function EventTabs({
  event,
}: {
  event: { id: string; title: string; status: EventStatus; starts_at: string; timezone: string }
}) {
  const tab = ({ isActive }: { isActive: boolean }) =>
    cn(
      'inline-flex min-h-11 items-center border-b-2 px-1 text-sm font-medium transition-colors duration-(--pv-color-duration)',
      isActive
        ? 'border-gold text-foreground'
        : 'border-transparent text-muted-foreground hover:text-foreground',
    )
  return (
    <div>
      <Link
        to="/organiser"
        className="relative text-[13px] text-muted-foreground before:absolute before:-inset-x-2 before:-inset-y-3.5 hover:text-foreground"
      >
        ← All events
      </Link>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="font-display text-[28px] leading-[1.15] font-bold">{event.title}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-muted-foreground">
            <StatusChip status={event.status} />
            <span>{formatEventDateTime(event.starts_at, event.timezone)}</span>
          </div>
        </div>
        {event.status === 'published' && (
          <Link to={`/scan/${event.id}`} className={buttonVariants({ variant: 'ghost' })}>
            <ScanLine aria-hidden />
            Open scanner
          </Link>
        )}
      </div>
      <nav aria-label="Event pages" className="mt-4 flex gap-6 border-b border-border">
        <NavLink end to={`/organiser/events/${event.id}/dashboard`} className={tab}>
          Dashboard
        </NavLink>
        <NavLink end to={`/organiser/events/${event.id}/attendees`} className={tab}>
          Attendees
        </NavLink>
        <NavLink end to={`/organiser/events/${event.id}`} className={tab}>
          Edit event
        </NavLink>
      </nav>
    </div>
  )
}
