import { STATUS_LABEL, type EventStatus } from '@/lib/events'
import { cn } from '@/lib/utils'

/** Status as a small label with a dot; never colour alone (DESIGN.md dashboard guidance). */
export function StatusChip({ status }: { status: EventStatus }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-[13px] font-medium',
        status === 'draft' && 'text-muted-foreground',
        status === 'published' && 'text-success',
        status === 'cancelled' && 'text-danger',
      )}
    >
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {STATUS_LABEL[status]}
    </span>
  )
}
