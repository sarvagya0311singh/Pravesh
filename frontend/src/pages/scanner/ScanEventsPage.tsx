import { useQuery } from '@tanstack/react-query'
import { ChevronRight, ScanLine } from 'lucide-react'
import { Link } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { Wordmark } from '@/components/layout/Wordmark'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { fetchScanEvents, type ScanEvent, type ScanRole } from '@/lib/checkin'
import { formatEventDateTime, formatWhen } from '@/lib/datetime'

const ROLE_LABEL: Record<ScanRole, string> = {
  organiser: 'Your event',
  admin: 'Admin',
  staff: 'Door team',
}

function EventRow({ event }: { event: ScanEvent }) {
  return (
    <li>
      <Link
        to={`/scan/${event.id}`}
        className="hover:bg-raised flex min-h-[72px] press items-center gap-3 rounded-lg border border-border bg-card px-4 py-3"
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate text-base font-semibold text-foreground">
            {event.title}
          </span>
          <span className="block truncate text-[13px] text-text-secondary">
            {formatWhen(event.starts_at, event.timezone)} · {event.venue_name}
          </span>
          <span className="mt-1 flex items-center gap-2 text-[13px]">
            {event.is_open ? (
              <span className="flex items-center gap-1.5 font-medium text-success">
                <span aria-hidden className="size-1.5 rounded-full bg-success" />
                Check-in open
              </span>
            ) : (
              <span className="text-muted-foreground">
                Opens {formatEventDateTime(event.opens_at, event.timezone)}
              </span>
            )}
            <span className="text-muted-foreground">· {ROLE_LABEL[event.role]}</span>
          </span>
        </span>
        <ChevronRight aria-hidden className="size-5 shrink-0 text-muted-foreground" />
      </Link>
    </li>
  )
}

/** /scan: the events I may scan (D-056), soonest first. The installed scanner opens here. */
export function ScanEventsPage() {
  useDocumentTitle('Scanner')
  const { data, error, refetch } = useQuery({
    queryKey: ['checkin', 'events'],
    queryFn: ({ signal }) => fetchScanEvents(signal),
  })
  return (
    <div className="mx-auto min-h-dvh max-w-[640px] px-5 pt-[env(safe-area-inset-top)] pb-10">
      <header className="flex h-14 items-center justify-between">
        <Wordmark />
        <Link
          to="/account"
          className="inline-flex min-h-11 items-center text-sm text-muted-foreground hover:text-foreground"
        >
          Account
        </Link>
      </header>
      <h1 className="mt-4 text-[28px] leading-tight font-semibold">Scan tickets</h1>
      <p className="mt-1 text-text-secondary">Pick the event you’re checking guests in for.</p>
      <div className="mt-6">
        {data === undefined ? (
          error ? (
            <LoadError
              title="We couldn't load your events"
              error={error}
              onRetry={() => refetch()}
            />
          ) : (
            <p role="status" className="text-muted-foreground">
              Loading your events…
            </p>
          )
        ) : data.length === 0 ? (
          <div className="flex flex-col items-center rounded-lg border border-border bg-card px-6 py-10 text-center">
            <ScanLine aria-hidden className="size-8 text-muted-foreground" />
            <h2 className="mt-3 text-lg font-semibold">No events to scan</h2>
            <p className="mt-1 max-w-[36ch] text-sm text-text-secondary">
              When an organiser adds you to their door team, the event shows up here. Organisers see
              their own published events.
            </p>
          </div>
        ) : (
          <ul aria-label="Events to scan" className="flex flex-col gap-3">
            {data.map((event) => (
              <EventRow key={event.id} event={event} />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
