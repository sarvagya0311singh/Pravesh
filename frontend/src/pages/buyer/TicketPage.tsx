import { useQuery } from '@tanstack/react-query'
import { Ban, CalendarPlus, ChevronLeft, Sun } from 'lucide-react'
import { useEffect } from 'react'
import { Link, useParams } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { EmailTicketsButton } from '@/components/tickets/EmailTicketsButton'
import { Perforation } from '@/components/tickets/Perforation'
import { QrCode } from '@/components/tickets/QrCode'
import { TicketStatusLabel } from '@/components/tickets/TicketStatusLabel'
import { Button, buttonVariants } from '@/components/ui/button'
import { ApiError } from '@/lib/api'
import { formatEventDateTime } from '@/lib/datetime'
import { calendarUrl, fetchTicket, voidReasonLabel, type Ticket } from '@/lib/tickets'

function TopBar() {
  return (
    <header className="mx-auto flex h-14 max-w-[480px] items-center px-3">
      <Link
        to="/tickets"
        className="inline-flex min-h-11 press items-center gap-1 rounded-lg px-2 text-sm font-medium text-text-secondary hover:text-foreground"
      >
        <ChevronLeft aria-hidden className="size-5" />
        My tickets
      </Link>
    </header>
  )
}

function TicketView({ ticket }: { ticket: Ticket }) {
  const { event } = ticket
  const place = [event.venue_name, event.venue_address, event.city].filter(Boolean).join(', ')
  return (
    <>
      <article
        aria-labelledby="ticket-title"
        className="rounded-lg border-[1.5px] border-foreground/8 bg-stub"
      >
        <div className="px-5 pt-5 pb-4">
          <p className="text-[13px] font-medium text-muted-foreground">{ticket.tier_name}</p>
          <h1
            id="ticket-title"
            className="mt-1 font-display text-[28px] leading-[1.15] font-bold text-foreground"
          >
            {event.title}
          </h1>
          <p className="mt-2 text-text-secondary">
            {formatEventDateTime(event.starts_at, event.timezone)}
          </p>
          {place && <p className="mt-0.5 text-sm text-muted-foreground">{place}</p>}
        </div>

        <Perforation />

        <div className="p-5">
          {ticket.qr ? (
            <div className="mx-auto max-w-[320px] rounded-lg bg-qr-paper p-2">
              <QrCode value={ticket.qr} label={`QR code for ticket ${ticket.code}`} />
            </div>
          ) : (
            <div
              role="status"
              className="flex flex-col items-center gap-2 rounded-lg border border-danger/40 bg-danger/10 px-5 py-8 text-center"
            >
              <Ban aria-hidden className="size-8 text-danger" />
              <p className="font-semibold text-danger">This ticket isn’t valid</p>
              <p className="text-sm text-text-secondary">{voidReasonLabel(ticket.void_reason)}</p>
            </div>
          )}

          <dl className="mt-5 flex items-end justify-between gap-4">
            <div>
              <dt className="text-[13px] font-medium text-muted-foreground">Ticket code</dt>
              <dd className="mt-0.5 font-mono text-[22px] leading-tight font-semibold tracking-[0.12em] text-foreground select-all">
                {ticket.code}
              </dd>
            </div>
            <div className="text-right">
              <dt className="text-[13px] font-medium text-muted-foreground">Status</dt>
              <dd className="mt-1">
                <TicketStatusLabel status={ticket.status} className="text-[15px]" />
              </dd>
            </div>
          </dl>
        </div>
      </article>

      {ticket.status === 'valid' && (
        <p className="mt-4 flex gap-2.5 px-1 text-sm text-muted-foreground">
          <Sun aria-hidden className="mt-0.5 size-4 shrink-0" />
          Turn your screen brightness up so the door scanner reads it quickly. If it won’t scan,
          staff can type the ticket code.
        </p>
      )}
      {ticket.status === 'used' && ticket.checked_in_at && (
        <p className="mt-4 px-1 text-sm text-muted-foreground">
          Checked in at {formatEventDateTime(ticket.checked_in_at, event.timezone)}.
        </p>
      )}
      <div className="mt-4 flex flex-col gap-2">
        {ticket.status === 'valid' && !event.is_past && (
          <Button asChild variant="secondary" size="lg" className="w-full">
            <a href={calendarUrl(ticket.id)} download>
              <CalendarPlus aria-hidden />
              Add to calendar
            </a>
          </Button>
        )}
        {ticket.status === 'valid' && !event.is_past && (
          <EmailTicketsButton orderId={ticket.order_id} />
        )}
        <Link
          to={`/e/${event.slug}`}
          className={buttonVariants({ variant: 'ghost', size: 'lg', className: 'w-full' })}
        >
          Event details
        </Link>
      </div>
    </>
  )
}

/** /tickets/:id: one ticket, with a large QR on a white panel, made for a phone in one hand. */
export function TicketPage() {
  const { ticketId = '' } = useParams()
  const query = useQuery({
    queryKey: ['ticket', ticketId],
    queryFn: ({ signal }) => fetchTicket(ticketId, signal),
  })
  useEffect(() => {
    document.title = query.data
      ? `Ticket · ${query.data.event.title} · Pravesh`
      : 'Ticket · Pravesh'
  }, [query.data])

  const notFound = query.error instanceof ApiError && query.error.status === 404
  return (
    <div className="min-h-dvh pb-10">
      <TopBar />
      <main className="mx-auto max-w-[480px] px-5 pt-1">
        {query.data ? (
          <TicketView ticket={query.data} />
        ) : query.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading your ticket…
          </p>
        ) : notFound ? (
          <section className="rounded-lg border border-border bg-card p-6">
            <h1 className="font-semibold">We couldn’t find this ticket</h1>
            <p role="alert" className="mt-1 text-sm text-muted-foreground">
              It may belong to another account. Your own tickets are under My tickets.
            </p>
          </section>
        ) : (
          <LoadError
            titleAs="h1"
            title="We couldn’t load this ticket"
            error={query.error}
            onRetry={() => query.refetch()}
          />
        )}
      </main>
    </div>
  )
}
