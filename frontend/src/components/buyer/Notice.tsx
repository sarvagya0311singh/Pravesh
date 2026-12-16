import { cn } from '@/lib/utils'

const ICON = { danger: 'text-danger', urgent: 'text-urgency', neutral: 'text-muted-foreground' }
const TITLE = { danger: 'text-danger', urgent: 'text-foreground', neutral: 'text-foreground' }

/** A card-styled message with an icon: event state, checkout problems, hold expiry. */
export function Notice({
  tone,
  icon,
  title,
  children,
}: {
  tone: 'danger' | 'neutral' | 'urgent'
  icon: React.ReactNode
  title: string
  children?: React.ReactNode
}) {
  return (
    <div role="status" className="flex gap-3 rounded-lg border border-border bg-card p-4">
      <span aria-hidden className={cn('mt-px shrink-0', ICON[tone])}>
        {icon}
      </span>
      <div>
        <p className={cn('leading-[1.35] font-semibold', TITLE[tone])}>{title}</p>
        {children && (
          <div className="mt-1 text-sm leading-[1.45] text-muted-foreground">{children}</div>
        )}
      </div>
    </div>
  )
}
