import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { useDeferredValue, useId, useState } from 'react'
import { useParams } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { EventTabs } from '@/components/dashboard/EventTabs'
import { RefundDialog } from '@/components/dashboard/RefundDialog'
import { OrganiserLayout } from '@/components/organiser/OrganiserLayout'
import { RowCard, RowCards } from '@/components/organiser/RowCards'
import { Button, buttonVariants } from '@/components/ui/button'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { useWideLayout } from '@/hooks/useMediaQuery'
import {
  exportUrl,
  formatCount,
  getAttendees,
  getDashboard,
  TICKET_STATUS_LABEL,
  type Attendee,
  type TicketStatus,
} from '@/lib/dashboard'
import { formatDay, formatTime } from '@/lib/datetime'
import { cn } from '@/lib/utils'

export const PER_PAGE = 50

const VOID_LABEL: Record<string, string> = {
  organiser_refund: 'refunded by you',
  refunded: 'refunded',
  event_cancelled: 'event cancelled',
}

function StatusCell({ a, timeZone }: { a: Attendee; timeZone: string }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 font-medium whitespace-nowrap',
        a.status === 'valid' && 'text-text-secondary',
        a.status === 'used' && 'text-success',
        a.status === 'void' && 'text-danger',
      )}
    >
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {TICKET_STATUS_LABEL[a.status]}
      {a.status === 'used' && a.checked_in_at && (
        <span className="font-normal text-muted-foreground">
          {formatTime(a.checked_in_at, timeZone, false)}
          {a.checked_in_by && ` · ${a.checked_in_by}`}
        </span>
      )}
      {a.status === 'void' && a.void_reason && (
        <span className="font-normal text-muted-foreground">
          {VOID_LABEL[a.void_reason] ?? a.void_reason}
        </span>
      )}
    </span>
  )
}

const field =
  'h-11 max-w-full lg:h-10 rounded-md border border-border bg-raised px-3 text-sm outline-none focus-visible:border-gold focus-visible:ring-3 focus-visible:ring-gold/30'

export function AttendeesPage() {
  const { eventId = '' } = useParams()
  const ids = useId()
  const [q, setQ] = useState('')
  const [tier, setTier] = useState('')
  const [status, setStatus] = useState<TicketStatus | ''>('')
  const [page, setPage] = useState(1)
  const search = useDeferredValue(q)

  const dashboard = useQuery({
    queryKey: ['organiser', 'dashboard', eventId],
    queryFn: ({ signal }) => getDashboard(eventId, signal),
  })
  const list = useQuery({
    queryKey: ['organiser', 'attendees', eventId, search, tier, status, page],
    queryFn: ({ signal }) =>
      getAttendees(eventId, { q: search, tier, status, page, perPage: PER_PAGE }, signal),
    placeholderData: keepPreviousData,
  })
  const event = dashboard.data?.event
  const wide = useWideLayout()
  useDocumentTitle(event ? `Attendees · ${event.title}` : 'Attendees')

  const total = list.data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PER_PAGE))
  const first = total === 0 ? 0 : (page - 1) * PER_PAGE + 1
  const last = Math.min(page * PER_PAGE, total)

  return (
    <OrganiserLayout>
      {event ? (
        <EventTabs event={event} />
      ) : dashboard.isError ? (
        <LoadError
          quiet
          title="We couldn't load this event"
          error={dashboard.error}
          onRetry={() => dashboard.refetch()}
        />
      ) : null}

      <div className="mt-6 flex flex-wrap items-end justify-between gap-3">
        <form
          role="search"
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => e.preventDefault()}
        >
          <div className="flex flex-col gap-1.5">
            <label htmlFor={`${ids}-q`} className="text-[13px] font-medium text-text-secondary">
              Search
            </label>
            <input
              id={`${ids}-q`}
              type="search"
              value={q}
              maxLength={100}
              placeholder="Name, email or ticket code"
              onChange={(e) => {
                setQ(e.target.value)
                setPage(1)
              }}
              className={cn(field, 'w-72')}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor={`${ids}-tier`} className="text-[13px] font-medium text-text-secondary">
              Tier
            </label>
            <select
              id={`${ids}-tier`}
              value={tier}
              onChange={(e) => {
                setTier(e.target.value)
                setPage(1)
              }}
              className={field}
            >
              <option value="">All tiers</option>
              {dashboard.data?.tiers.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor={`${ids}-status`}
              className="text-[13px] font-medium text-text-secondary"
            >
              Status
            </label>
            <select
              id={`${ids}-status`}
              value={status}
              onChange={(e) => {
                setStatus(e.target.value as TicketStatus | '')
                setPage(1)
              }}
              className={field}
            >
              <option value="">Any status</option>
              <option value="valid">Valid</option>
              <option value="used">Checked in</option>
              <option value="void">Void</option>
            </select>
          </div>
        </form>
        <div className="flex gap-2">
          <a
            href={exportUrl(eventId, 'attendees')}
            download
            className={buttonVariants({ variant: 'ghost' })}
          >
            <Download aria-hidden />
            Attendees CSV
          </a>
          <a
            href={exportUrl(eventId, 'orders')}
            download
            className={buttonVariants({ variant: 'ghost' })}
          >
            <Download aria-hidden />
            Orders CSV
          </a>
        </div>
      </div>

      <div className="mt-4">
        {!list.data && list.isError && (
          <LoadError
            quiet
            title="We couldn't load the attendees"
            error={list.error}
            onRetry={() => list.refetch()}
          />
        )}
        {!wide && list.data && total > 0 && (
          <RowCards framed label="Attendees, one card per ticket">
            {list.data.items.map((a) => (
              <RowCard
                key={a.id}
                title={a.buyer_name}
                subtitle={a.buyer_email}
                status={event && <StatusCell a={a} timeZone={event.timezone} />}
                fields={[
                  { label: 'Ticket', value: a.code },
                  { label: 'Tier', value: a.tier_name },
                  { label: 'Order', value: a.order_ref },
                  {
                    label: 'Paid',
                    value:
                      a.paid_at && event
                        ? `${formatDay(a.paid_at, event.timezone)}, ${formatTime(a.paid_at, event.timezone, false)}`
                        : '—',
                  },
                ]}
                actions={
                  a.order_status === 'paid' &&
                  event && (
                    <RefundDialog
                      eventId={eventId}
                      seatsReturn={event.refund_returns_seats}
                      target={{
                        orderId: a.order_id,
                        orderRef: a.order_ref,
                        buyerName: a.buyer_name,
                        tickets: a.order_tickets,
                        totalPaise: a.order_total_paise,
                      }}
                    />
                  )
                }
              />
            ))}
          </RowCards>
        )}
        {!wide && list.data && total === 0 && (
          <p className="rounded-lg border border-border bg-card p-6 text-sm text-muted-foreground">
            {q || tier || status ? 'No tickets match these filters.' : 'No tickets sold yet.'}
          </p>
        )}
        {wide && (list.data || !list.isError) && (
          <div className="relative overflow-x-auto rounded-lg border border-border bg-card">
            <table className="w-full min-w-[960px] text-[13px]">
              <caption className="sr-only">Attendees, one row per ticket</caption>
              <thead>
                <tr className="border-b border-border text-left text-muted-foreground">
                  <th scope="col" className="h-10 px-4 font-medium">
                    Ticket
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    Tier
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    Status
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    Buyer
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    Order
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    Paid
                  </th>
                  <th scope="col" className="w-24 px-4">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {list.data?.items.map((a) => (
                  <tr key={a.id}>
                    <td className="h-10 px-4 font-medium tabular-nums">{a.code}</td>
                    <td className="px-4">{a.tier_name}</td>
                    <td className="px-4">
                      {event && <StatusCell a={a} timeZone={event.timezone} />}
                    </td>
                    <td className="px-4 py-2">
                      <div>{a.buyer_name}</div>
                      <div className="text-muted-foreground">{a.buyer_email}</div>
                    </td>
                    <td className="px-4 tabular-nums">{a.order_ref}</td>
                    <td className="px-4 whitespace-nowrap text-text-secondary">
                      {a.paid_at && event
                        ? `${formatDay(a.paid_at, event.timezone)}, ${formatTime(a.paid_at, event.timezone, false)}`
                        : '—'}
                    </td>
                    <td className="px-4 py-1.5 text-right">
                      {a.order_status === 'paid' && event && (
                        <RefundDialog
                          compact
                          eventId={eventId}
                          seatsReturn={event.refund_returns_seats}
                          target={{
                            orderId: a.order_id,
                            orderRef: a.order_ref,
                            buyerName: a.buyer_name,
                            tickets: a.order_tickets,
                            totalPaise: a.order_total_paise,
                          }}
                        />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {list.data && total === 0 && (
              <p className="p-6 text-sm text-muted-foreground">
                {q || tier || status ? 'No tickets match these filters.' : 'No tickets sold yet.'}
              </p>
            )}
          </div>
        )}
        <div className="mt-3 flex items-center justify-between text-[13px] text-muted-foreground">
          <span aria-live="polite">
            {total > 0
              ? `${formatCount(first)}–${formatCount(last)} of ${formatCount(total)} tickets`
              : ''}
          </span>
          <div className="flex gap-2">
            <Button
              variant="ghost"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              Previous
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </div>
    </OrganiserLayout>
  )
}
