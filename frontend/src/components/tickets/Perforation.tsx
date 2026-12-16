import { cn } from '@/lib/utils'

/**
 * The tear line of a ticket (DESIGN.md "Ticket language"): a dashed hairline across the
 * stub with a half-circle notch cut into each side, in the page colour.
 */
export function Perforation({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn('relative', className)}>
      <div className="border-t-[1.5px] border-dashed border-border" />
      {(['left', 'right'] as const).map((side) => (
        <span
          key={side}
          className={cn(
            'absolute top-0 size-3.5 -translate-y-1/2 rounded-full border-[1.5px] border-border bg-background',
            side === 'left'
              ? '-left-[8.5px] [clip-path:inset(0_0_0_50%)]'
              : '-right-[8.5px] [clip-path:inset(0_50%_0_0)]',
          )}
        />
      ))}
    </div>
  )
}
