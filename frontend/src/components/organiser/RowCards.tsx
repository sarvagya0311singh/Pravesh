import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

/**
 * Organiser and admin lists on phones (below 768px; D-082, D-083, DESIGN.md "Lists on
 * phones"): one card per row instead of a table that scrolls sideways. The quiet dashboard
 * style: hairline dividers, no icon tiles, no ticket notches.
 *
 * `framed` draws the card's own border, for a list that isn't already inside a panel.
 */
export function RowCards({
  label,
  framed = false,
  className,
  children,
}: {
  label: string
  framed?: boolean
  className?: string
  children: ReactNode
}) {
  return (
    <ul
      aria-label={label}
      className={cn(
        'divide-y divide-border',
        framed && 'rounded-lg border border-border bg-card px-4',
        className,
      )}
    >
      {children}
    </ul>
  )
}

export interface RowField {
  label: string
  value: ReactNode
  /** Takes the card's full width (long text such as an email or a note). */
  wide?: boolean
}

/** One row as a card: what identifies it first, then its status, then labelled values, then
 * every action the table row has (44px targets). */
export function RowCard({
  title,
  subtitle,
  status,
  fields = [],
  actions,
  className,
}: {
  title: ReactNode
  subtitle?: ReactNode
  status?: ReactNode
  fields?: RowField[]
  actions?: ReactNode
  className?: string
}) {
  return (
    <li className={cn('flex min-w-0 flex-col gap-2.5 py-3', className)}>
      <div className="min-w-0">
        <div className="text-sm leading-[1.35] font-medium [overflow-wrap:anywhere]">{title}</div>
        {subtitle && (
          <div className="text-[13px] [overflow-wrap:anywhere] text-muted-foreground">
            {subtitle}
          </div>
        )}
        {status && <div className="mt-1 text-[13px]">{status}</div>}
      </div>
      {fields.length > 0 && (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-[13px]">
          {fields.map((f) => (
            <div key={f.label} className={cn('min-w-0', f.wide && 'col-span-2')}>
              <dt className="text-muted-foreground">{f.label}</dt>
              <dd className="[overflow-wrap:anywhere] tabular-nums">{f.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </li>
  )
}
