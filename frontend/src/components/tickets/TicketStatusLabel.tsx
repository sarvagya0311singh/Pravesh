import { Ban, CircleCheck, ScanLine } from 'lucide-react'

import { STATUS_LABEL, type TicketStatus } from '@/lib/tickets'
import { cn } from '@/lib/utils'

const TONE: Record<TicketStatus, string> = {
  valid: 'text-success',
  used: 'text-muted-foreground',
  void: 'text-danger',
}
const ICON = { valid: CircleCheck, used: ScanLine, void: Ban }

/** A ticket's state as an icon and a word (never colour alone). */
export function TicketStatusLabel({
  status,
  className,
}: {
  status: TicketStatus
  className?: string
}) {
  const Icon = ICON[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-[13px] font-medium',
        TONE[status],
        className,
      )}
    >
      <Icon aria-hidden className="size-4" />
      {STATUS_LABEL[status]}
    </span>
  )
}
