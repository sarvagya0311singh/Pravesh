import { ORDER_STATUS_LABEL, type OrderStatus } from '@/lib/dashboard'
import { cn } from '@/lib/utils'

/** Order status as a small label with a dot, never colour alone (DESIGN.md). */
export function OrderStatusLabel({ status, failed }: { status: OrderStatus; failed?: boolean }) {
  const label = failed ? 'Refund failed' : ORDER_STATUS_LABEL[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-[13px] font-medium whitespace-nowrap',
        status === 'paid' && 'text-success',
        status === 'refund_pending' && 'text-urgency',
        (status === 'refunded' || status === 'expired' || status === 'cancelled') &&
          'text-muted-foreground',
        status === 'pending_payment' && 'text-text-secondary',
        failed && 'text-danger',
      )}
    >
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {label}
    </span>
  )
}
