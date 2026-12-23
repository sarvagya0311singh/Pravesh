import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { listMyOrders, STATUS_LABEL, type Order, type OrderStatus } from '@/lib/checkout'
import { formatWhen } from '@/lib/datetime'
import { formatRupees } from '@/lib/money'
import { cn } from '@/lib/utils'

const STATUS_TONE: Record<OrderStatus, string> = {
  pending_payment: 'text-urgency',
  paid: 'text-success',
  expired: 'text-muted-foreground',
  cancelled: 'text-muted-foreground',
  refund_pending: 'text-text-secondary',
  refunded: 'text-text-secondary',
}

function ticketsLabel(order: Order): string {
  return order.items.map((i) => `${i.quantity} × ${i.tier_name}`).join(', ')
}

/** "Your orders" on /account: newest first (GET /api/me/orders). */
export function OrdersList() {
  const query = useQuery({
    queryKey: ['my-orders'],
    queryFn: ({ signal }) => listMyOrders(signal),
  })

  return (
    <section
      className="rounded-lg border border-border bg-card p-6"
      aria-labelledby="orders-heading"
    >
      <h2 id="orders-heading" className="text-xl leading-[1.3] font-semibold">
        Your orders
      </h2>
      {query.data === undefined ? (
        query.isError ? (
          <LoadError
            className="mt-3 border-0 bg-transparent p-0"
            title="We couldn't load your orders"
            error={query.error}
            onRetry={() => query.refetch()}
          />
        ) : (
          <p role="status" className="mt-2 text-sm text-muted-foreground">
            Loading your orders…
          </p>
        )
      ) : query.data.length === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">
          No orders yet.{' '}
          <Link to="/" className="font-medium text-gold-text hover:underline">
            See what's on
          </Link>
        </p>
      ) : (
        <ul className="mt-3 flex flex-col divide-y divide-border">
          {query.data.map((order) => (
            <li key={order.id}>
              <Link
                to={
                  order.status === 'expired' || order.status === 'cancelled'
                    ? order.event
                      ? `/e/${order.event.slug}`
                      : `/checkout?order=${order.id}`
                    : `/checkout?order=${order.id}`
                }
                className="hover:bg-raised -mx-2 flex min-h-11 press items-start justify-between gap-4 rounded-lg px-2 py-3"
              >
                <span className="min-w-0">
                  <span className="block leading-[1.35] font-semibold text-foreground">
                    {order.event?.title ?? 'Event'}
                  </span>
                  {order.event && (
                    <span className="block text-sm leading-[1.45] text-text-secondary">
                      {formatWhen(order.event.starts_at, order.event.timezone)}
                    </span>
                  )}
                  <span className="block text-sm leading-[1.45] text-muted-foreground">
                    {ticketsLabel(order)}
                  </span>
                </span>
                <span className="flex shrink-0 flex-col items-end">
                  <span className="font-semibold text-foreground tabular-nums">
                    {formatRupees(order.total_paise)}
                  </span>
                  <span className={cn('text-[13px] font-medium', STATUS_TONE[order.status])}>
                    {STATUS_LABEL[order.status]}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
