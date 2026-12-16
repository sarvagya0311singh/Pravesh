import { ArrowRight } from 'lucide-react'

import type { PublicTier } from '@/lib/catalogue'
import { formatRupees } from '@/lib/money'
import { bookLabel, summaryLabel, totalPaise, totalTickets, type Selection } from '@/lib/selection'

/**
 * The checkout CTA (DESIGN.md "Checkout bar"): 56px, the summary and total on the left and
 * the exact action on the right. With nothing selected it is a quiet, unpressable bar.
 */
export function BookCta({
  selection,
  tiers,
  onBook,
  emptyLabel = 'Add tickets to continue',
  blockedLabel,
}: {
  selection: Selection
  tiers: PublicTier[]
  onBook: () => void
  emptyLabel?: string
  /** When set, booking isn't possible here (e.g. a draft preview) and this is shown. */
  blockedLabel?: string
}) {
  const count = totalTickets(selection)
  if (count === 0 || blockedLabel) {
    return (
      <div
        role="button"
        aria-disabled="true"
        className="flex h-14 w-full items-center justify-center rounded-xl bg-cta-disabled px-5 text-base font-semibold text-muted-foreground"
      >
        {blockedLabel ?? emptyLabel}
      </div>
    )
  }
  return (
    <button
      type="button"
      onClick={onBook}
      className="flex h-14 w-full press items-center justify-between gap-3 rounded-xl bg-gold px-5 text-on-gold hover:bg-gold/88 focus-visible:ring-3 focus-visible:ring-gold/50 focus-visible:outline-none"
    >
      <span className="flex min-w-0 flex-col items-start text-left">
        <span className="truncate text-xs leading-[1.35] font-medium">
          {summaryLabel(selection, tiers)}
        </span>
        <span className="text-lg leading-[1.2] font-semibold tabular-nums">
          {formatRupees(totalPaise(selection, tiers))}
        </span>
      </span>
      <span className="flex shrink-0 items-center gap-2 text-base leading-[1.2] font-semibold">
        {bookLabel(selection)}
        <ArrowRight className="size-5" aria-hidden />
      </span>
    </button>
  )
}
