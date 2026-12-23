import { useQuery } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { useEffect } from 'react'
import { Link } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { DateStub } from '@/components/buyer/DateStub'
import { SiteHeader } from '@/components/buyer/SiteHeader'
import { Perforation } from '@/components/tickets/Perforation'
import { TicketStatusLabel } from '@/components/tickets/TicketStatusLabel'
import { buttonVariants } from '@/components/ui/button'
import { formatWhen } from '@/lib/datetime'
import { fetchMyTickets, type EventTickets } from '@/lib/tickets'
import { cn } from '@/lib/utils'

function EventStub({ group }: { group: EventTickets }) {
  const { event, tickets } = group
  const cancelled = event.status === 'cancelled'
  const count = tickets.length
  return (
    <li
      className={cn(
        'rounded-lg border-[1.5px] border-foreground/8 bg-stub',
        event.is_past && 'bg-stub-soldout',
      )}
    >
      <div className="flex gap-4 p-4">
        <DateStub utc={event.starts_at} timeZone={event.timezone} />
        <div className="min-w-0">
          <h2 className="font-display text-[22px] leading-[1.15] font-bold text-foreground">
            {event.title}
          </h2>
          <p className="mt-1 text-sm text-text-secondary">
            {formatWhen(event.starts_at, event.timezone)}
          </p>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {[event.venue_name, event.city].filter(Boolean).join(' · ')}
          </p>
          {cancelled && (
            <p className="mt-1 text-sm font-medium text-danger">This event was cancelled</p>
          )}
        </div>
      </div>
      <Perforation />
      <ul aria-label={`${count} ${count === 1 ? 'ticket' : 'tickets'} for ${event.title}`}>
        {tickets.map((ticket, index) => (
          <li key={ticket.id} className={cn(index > 0 && 'border-t border-border')}>
            <Link
              to={`/tickets/${ticket.id}`}
              className="hover:bg-raised flex min-h-16 press items-center justify-between gap-3 px-4 py-3 transition-colors duration-(--pv-color-duration) ease-out-snap"
            >
              <span className="min-w-0">
                <span className="block text-[15px] leading-[1.35] font-semibold text-foreground">
                  {ticket.tier_name}
                  <span className="sr-only">
                    , ticket {index + 1} of {count}
                  </span>
                </span>
                <span className="block font-mono text-sm tracking-[0.08em] text-muted-foreground">
                  {ticket.code}
                </span>
              </span>
              <span className="flex shrink-0 items-center gap-2">
                <TicketStatusLabel status={ticket.status} />
                <ChevronRight aria-hidden className="size-5 text-muted-foreground" />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </li>
  )
}

/** /tickets: the buyer's tickets, upcoming events first, each as a ticket stub. */
export function MyTicketsPage() {
  useEffect(() => {
    document.title = 'My tickets · Pravesh'
  }, [])
  const query = useQuery({
    queryKey: ['my-tickets'],
    queryFn: ({ signal }) => fetchMyTickets(signal),
  })
  const upcoming = query.data?.filter((g) => !g.event.is_past) ?? []
  const past = query.data?.filter((g) => g.event.is_past) ?? []

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[640px] px-5 pt-6 pb-16">
        <h1 className="text-xl leading-[1.3] font-semibold">My tickets</h1>
        {query.data === undefined ? (
          query.isError ? (
            <LoadError
              className="mt-4"
              title="We couldn't load your tickets"
              error={query.error}
              onRetry={() => query.refetch()}
            />
          ) : (
            <p role="status" className="mt-4 text-sm text-muted-foreground">
              Loading your tickets…
            </p>
          )
        ) : query.data.length === 0 ? (
          <section className="mt-4 rounded-lg border border-border bg-card p-6">
            <p className="font-semibold">No tickets yet</p>
            <p className="mt-1 text-sm text-muted-foreground">
              When you book, your tickets and their QR codes show up here.
            </p>
            <Link to="/" className={buttonVariants({ variant: 'secondary', className: 'mt-5' })}>
              See what’s on
            </Link>
          </section>
        ) : (
          <>
            {upcoming.length > 0 && (
              <ul className="mt-4 flex flex-col gap-4">
                {upcoming.map((g) => (
                  <EventStub key={g.event.slug} group={g} />
                ))}
              </ul>
            )}
            {past.length > 0 && (
              <section aria-labelledby="past-heading" className="mt-10">
                <h2
                  id="past-heading"
                  className="text-[17px] leading-[1.35] font-semibold text-text-secondary"
                >
                  Past events
                </h2>
                <ul className="mt-3 flex flex-col gap-4">
                  {past.map((g) => (
                    <EventStub key={g.event.slug} group={g} />
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  )
}
