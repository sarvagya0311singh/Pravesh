import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { useParams } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { FormAlert } from '@/components/auth/FormAlert'
import { EventTabs } from '@/components/dashboard/EventTabs'
import { OrderStatusLabel } from '@/components/dashboard/OrderStatusLabel'
import { RefundDialog } from '@/components/dashboard/RefundDialog'
import { SalesChart } from '@/components/dashboard/SalesChart'
import { OrganiserLayout } from '@/components/organiser/OrganiserLayout'
import { RowCard, RowCards } from '@/components/organiser/RowCards'
import { Button } from '@/components/ui/button'
import { useWideLayout } from '@/hooks/useMediaQuery'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { fetchCheckinStats, RECENT_LABEL } from '@/lib/checkin'
import {
  formatCount,
  getDashboard,
  ORDER_STATUS_LABEL,
  retryRefund,
  type Dashboard,
} from '@/lib/dashboard'
import { formatDay, formatTime } from '@/lib/datetime'
import { errorMessage } from '@/lib/errors'
import { formatRupees } from '@/lib/money'

export const CHECKIN_REFRESH_MS = 10_000
const DASHBOARD_REFRESH_MS = 60_000

function Panel({
  title,
  action,
  children,
  className,
}: {
  title: string
  action?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section
      aria-label={title}
      className={`rounded-lg border border-border bg-card ${className ?? ''}`}
    >
      <div className="flex min-h-12 items-center justify-between gap-3 border-b border-border px-4">
        <h2 className="text-[15px] font-semibold">{title}</h2>
        {action}
      </div>
      <div className="p-4">{children}</div>
    </section>
  )
}

/** A labelled number in a row of figures (not a hero metric: same size as its siblings). */
function Figure({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div>
      <dt className="text-[13px] text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold tabular-nums">{value}</dd>
      {note && <dd className="text-[12px] text-muted-foreground">{note}</dd>}
    </div>
  )
}

function FailedRefunds({ eventId, data }: { eventId: string; data: Dashboard }) {
  const queryClient = useQueryClient()
  const retry = useMutation({
    mutationFn: (orderId: string) => retryRefund(eventId, orderId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['organiser'] }),
  })
  if (data.refunds.failed.length === 0) return null
  return (
    <section
      role="alert"
      aria-label="Failed refunds"
      className="rounded-lg border border-danger/50 bg-danger/10 p-4"
    >
      <div className="flex gap-2.5 text-danger">
        <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
        <div>
          <h2 className="text-[15px] font-semibold">
            {data.refunds.failed.length === 1
              ? "A refund didn't go through"
              : `${data.refunds.failed.length} refunds didn't go through`}
          </h2>
          <p className="mt-0.5 text-sm">
            Razorpay couldn't return this money. The tickets stay void. Retry, and if it fails
            again, contact the buyer.
          </p>
        </div>
      </div>
      <ul className="mt-3 divide-y divide-danger/20 text-[13px]">
        {data.refunds.failed.map((f) => (
          <li key={f.order_id} className="flex flex-wrap items-center justify-between gap-3 py-2">
            <span>
              Order <span className="font-medium">{f.ref}</span> · {f.buyer_name || 'Buyer'} ·{' '}
              <span className="tabular-nums">{formatRupees(f.amount_paise)}</span>
              {f.failed_at && (
                <span className="text-muted-foreground">
                  {' '}
                  · failed {formatDay(f.failed_at, data.event.timezone)},{' '}
                  {formatTime(f.failed_at, data.event.timezone)}
                </span>
              )}
            </span>
            <Button
              size="sm"
              variant="secondary"
              disabled={retry.isPending}
              onClick={() => retry.mutate(f.order_id)}
            >
              Retry refund <span className="sr-only">for order {f.ref}</span>
            </Button>
          </li>
        ))}
      </ul>
      <FormAlert message={errorMessage(retry.error)} />
    </section>
  )
}

function LiveCheckin({ eventId, data }: { eventId: string; data: Dashboard }) {
  const { data: live } = useQuery({
    queryKey: ['organiser', 'checkin', eventId],
    queryFn: ({ signal }) => fetchCheckinStats(eventId, signal),
    // The dashboard brought the first numbers; then ask again every 10 seconds (D-059).
    initialData: data.checkin,
    staleTime: CHECKIN_REFRESH_MS,
    refetchInterval: CHECKIN_REFRESH_MS,
  })
  const tz = data.event.timezone
  return (
    <Panel
      title="Check-in"
      action={<span className="text-[12px] text-muted-foreground">Updates every 10 seconds</span>}
    >
      <p className="text-lg font-semibold tabular-nums" aria-live="polite">
        {formatCount(live.checked_in)}
        <span className="text-muted-foreground"> / {formatCount(live.total)} checked in</span>
      </p>
      {live.tiers.length > 0 && (
        <table className="mt-3 w-full text-[13px]">
          <caption className="sr-only">Check-in per tier</caption>
          <tbody className="divide-y divide-border">
            {live.tiers.map((t) => (
              <tr key={t.name}>
                <th scope="row" className="h-10 text-left font-normal">
                  {t.name}
                </th>
                <td className="text-right tabular-nums">
                  {formatCount(t.checked_in)}
                  <span className="text-muted-foreground"> / {formatCount(t.total)}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h3 className="mt-4 text-[13px] font-medium text-text-secondary">Last scans</h3>
      {live.recent.length === 0 ? (
        <p className="mt-1 text-[13px] text-muted-foreground">No scans yet.</p>
      ) : (
        <ul className="mt-1 divide-y divide-border text-[13px]">
          {live.recent.map((scan) => (
            <li key={`${scan.at}-${scan.code}`} className="flex justify-between gap-3 py-2">
              <span>
                <span className={scan.result === 'valid' ? 'text-success' : 'text-text-secondary'}>
                  {RECENT_LABEL[scan.result]}
                </span>
                {scan.code && <span className="text-muted-foreground"> · {scan.code}</span>}
                {scan.by && <span className="text-muted-foreground"> · {scan.by}</span>}
              </span>
              <span className="text-muted-foreground tabular-nums">
                {formatTime(scan.at, tz, false)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

function DashboardBody({ data }: { data: Dashboard }) {
  const { event, money, totals } = data
  const wide = useWideLayout()
  return (
    <div className="mt-6 flex flex-col gap-4">
      <FailedRefunds eventId={event.id} data={data} />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Tickets">
          <dl className="grid grid-cols-3 gap-4">
            <Figure
              label="Sold"
              value={formatCount(totals.sold)}
              note={`of ${formatCount(totals.quantity)}`}
            />
            <Figure label="On hold" value={formatCount(totals.held)} note="being paid for" />
            <Figure label="Remaining" value={formatCount(totals.remaining)} />
          </dl>
        </Panel>
        <Panel title="Money">
          <dl className="grid grid-cols-3 gap-4">
            <Figure label="Gross paid" value={formatRupees(money.gross_paise)} />
            <Figure
              label="Refunded"
              value={formatRupees(money.refunded_paise + money.refunding_paise)}
              note={
                money.refunding_paise > 0
                  ? `${formatRupees(money.refunding_paise)} still on its way`
                  : undefined
              }
            />
            <Figure label="Net" value={formatRupees(money.net_paise)} />
          </dl>
        </Panel>
      </div>

      <Panel title="Tiers">
        {!wide ? (
          <RowCards label="Tiers" className="-my-3">
            {data.tiers.map((t) => (
              <RowCard
                key={t.id}
                title={t.name}
                fields={[
                  { label: 'Price', value: formatRupees(t.price_paise) },
                  { label: 'Sold', value: formatCount(t.sold) },
                  { label: 'On hold', value: formatCount(t.held) },
                  { label: 'Remaining', value: formatCount(t.remaining) },
                  { label: 'Quantity', value: formatCount(t.quantity) },
                ]}
              />
            ))}
          </RowCards>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[560px] text-[13px]">
              <thead>
                <tr className="border-b border-border text-left text-muted-foreground">
                  <th scope="col" className="h-10 font-medium">
                    Tier
                  </th>
                  <th scope="col" className="text-right font-medium">
                    Price
                  </th>
                  <th scope="col" className="text-right font-medium">
                    Sold
                  </th>
                  <th scope="col" className="text-right font-medium">
                    On hold
                  </th>
                  <th scope="col" className="text-right font-medium">
                    Remaining
                  </th>
                  <th scope="col" className="text-right font-medium">
                    Quantity
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border tabular-nums">
                {data.tiers.map((t) => (
                  <tr key={t.id}>
                    <th scope="row" className="h-10 text-left font-medium">
                      {t.name}
                    </th>
                    <td className="text-right">{formatRupees(t.price_paise)}</td>
                    <td className="text-right">{formatCount(t.sold)}</td>
                    <td className="text-right">{formatCount(t.held)}</td>
                    <td className="text-right">{formatCount(t.remaining)}</td>
                    <td className="text-right text-muted-foreground">{formatCount(t.quantity)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[2fr_1fr]">
        <Panel title="Sales over time">
          <SalesChart days={data.sales_by_day} timeZone={event.timezone} />
        </Panel>
        <Panel title="Orders">
          <table className="w-full text-[13px]">
            <caption className="sr-only">Orders by status</caption>
            <thead>
              <tr className="border-b border-border text-left text-muted-foreground">
                <th scope="col" className="h-10 font-medium">
                  Status
                </th>
                <th scope="col" className="text-right font-medium">
                  Orders
                </th>
                <th scope="col" className="text-right font-medium">
                  Tickets
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border tabular-nums">
              {data.orders_by_status.map((s) => (
                <tr key={s.status}>
                  <th scope="row" className="h-10 text-left font-normal">
                    {ORDER_STATUS_LABEL[s.status]}
                  </th>
                  <td className="text-right">{formatCount(s.orders)}</td>
                  <td className="text-right">{formatCount(s.tickets)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {(data.refunds.pending > 0 || data.refunds.refunded > 0) && (
            <p className="mt-3 text-[13px] text-text-secondary">
              Refunds: {formatCount(data.refunds.refunded)} done
              {data.refunds.pending > 0 && `, ${formatCount(data.refunds.pending)} in progress`}.
            </p>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[2fr_1fr]">
        <Panel title="Recent orders">
          {data.recent_orders.length === 0 ? (
            <p className="text-sm text-muted-foreground">No orders yet.</p>
          ) : !wide ? (
            <RowCards label="Recent orders" className="-my-3">
              {data.recent_orders.map((o) => (
                <RowCard
                  key={o.id}
                  title={o.buyer_name}
                  status={<OrderStatusLabel status={o.status} failed={o.refund_failed} />}
                  fields={[
                    { label: 'Order', value: o.ref },
                    { label: 'Total', value: formatRupees(o.total_paise) },
                    { label: 'Tickets', value: o.tiers, wide: true },
                    ...(o.refund_reason
                      ? [{ label: 'Refund reason', value: o.refund_reason, wide: true }]
                      : []),
                  ]}
                  actions={
                    o.status === 'paid' && (
                      <RefundDialog
                        eventId={event.id}
                        seatsReturn={event.refund_returns_seats}
                        target={{
                          orderId: o.id,
                          orderRef: o.ref,
                          buyerName: o.buyer_name,
                          tickets: o.tickets,
                          totalPaise: o.total_paise,
                        }}
                      />
                    )
                  }
                />
              ))}
            </RowCards>
          ) : (
            <div className="relative overflow-x-auto">
              <table className="w-full min-w-[620px] text-[13px]">
                <thead>
                  <tr className="border-b border-border text-left text-muted-foreground">
                    <th scope="col" className="h-10 font-medium">
                      Order
                    </th>
                    <th scope="col" className="font-medium">
                      Buyer
                    </th>
                    <th scope="col" className="font-medium">
                      Tickets
                    </th>
                    <th scope="col" className="text-right font-medium">
                      Total
                    </th>
                    <th scope="col" className="pl-6 font-medium">
                      Status
                    </th>
                    <th scope="col" className="w-24">
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {data.recent_orders.map((o) => (
                    <tr key={o.id}>
                      <td className="h-10 font-medium tabular-nums">{o.ref}</td>
                      <td>{o.buyer_name}</td>
                      <td className="text-text-secondary">{o.tiers}</td>
                      <td className="text-right tabular-nums">{formatRupees(o.total_paise)}</td>
                      <td className="pl-6" title={o.refund_reason ?? undefined}>
                        <OrderStatusLabel status={o.status} failed={o.refund_failed} />
                      </td>
                      <td className="py-1.5 text-right">
                        {o.status === 'paid' && (
                          <RefundDialog
                            compact
                            eventId={event.id}
                            seatsReturn={event.refund_returns_seats}
                            target={{
                              orderId: o.id,
                              orderRef: o.ref,
                              buyerName: o.buyer_name,
                              tickets: o.tickets,
                              totalPaise: o.total_paise,
                            }}
                          />
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
        <LiveCheckin eventId={event.id} data={data} />
      </div>
    </div>
  )
}

export function EventDashboardPage() {
  const { eventId = '' } = useParams()
  const { data, isPending, error, refetch } = useQuery({
    queryKey: ['organiser', 'dashboard', eventId],
    queryFn: ({ signal }) => getDashboard(eventId, signal),
    refetchInterval: DASHBOARD_REFRESH_MS,
  })
  useDocumentTitle(data ? `Dashboard · ${data.event.title}` : 'Dashboard')

  return (
    <OrganiserLayout>
      {data ? (
        <>
          <EventTabs event={data.event} />
          {data.event.status === 'cancelled' && data.refunds.pending > 0 && (
            <p role="status" className="mt-4 text-sm text-urgency">
              This event is cancelled. {formatCount(data.refunds.pending)}{' '}
              {data.refunds.pending === 1 ? 'refund is' : 'refunds are'} still in progress.
            </p>
          )}
          <DashboardBody data={data} />
        </>
      ) : isPending ? (
        <p role="status" className="text-sm text-muted-foreground">
          Loading the dashboard…
        </p>
      ) : (
        <LoadError
          quiet
          title="We couldn't load the dashboard"
          error={error}
          onRetry={() => refetch()}
        />
      )}
    </OrganiserLayout>
  )
}
