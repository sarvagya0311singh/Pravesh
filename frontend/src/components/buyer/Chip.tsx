import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

/**
 * DESIGN.md chip: 28px, round, Raised fill, hairline border, 13px label. As a filter it is a
 * toggle button (aria-pressed); selected filters get the Stub Selected fill and a gold
 * border. The visible chip is 28px; the button around it reaches the 44px touch target.
 */
export function FilterChip({
  selected,
  className,
  children,
  ...props
}: ComponentProps<'button'> & { selected: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      className={cn('group flex min-h-11 shrink-0 press items-center', className)}
      {...props}
    >
      <span
        className={cn(
          'inline-flex h-7 items-center rounded-full border px-3 text-[13px] leading-[1.3] font-medium whitespace-nowrap transition-colors duration-(--pv-color-duration) ease-out-snap',
          selected
            ? 'border-gold bg-stub-selected text-gold-text'
            : 'bg-raised border-border text-text-secondary group-hover:text-foreground',
        )}
      >
        {children}
      </span>
    </button>
  )
}

/** A static label chip ("Comedy" on the hero's curtain). */
export function Chip({ className, ...props }: ComponentProps<'span'>) {
  return (
    <span
      className={cn(
        'bg-raised inline-flex h-7 items-center rounded-full border border-border px-3 text-[13px] leading-[1.3] font-medium text-text-secondary',
        className,
      )}
      {...props}
    />
  )
}
