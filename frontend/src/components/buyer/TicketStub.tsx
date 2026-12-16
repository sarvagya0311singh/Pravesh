import { Minus, Plus } from 'lucide-react'

import type { PublicTier } from '@/lib/catalogue'
import { formatDay, formatTime, formatWhen } from '@/lib/datetime'
import { formatRupees } from '@/lib/money'
import { cn } from '@/lib/utils'

const LOW_STOCK = 10 // fallback when the API doesn't say (it sends low_stock, D-035)

function unavailableLabel(state: string): string {
  if (state === 'ended') return 'Sales ended'
  if (state === 'sold_out') return 'Sold out'
  return 'Not available'
}

/**
 * One tier as a tear-off ticket (DESIGN.md "Ticket stub"): notches, a dashed perforation,
 * and a 112px right section with Add, a stepper, or the tier's sale state.
 */
export function TicketStub({
  tier,
  timeZone,
  quantity,
  canAdd,
  readOnly = false,
  onChange,
}: {
  tier: PublicTier
  timeZone: string
  quantity: number
  /** False at the order limit (or the tier's stock): Add and plus stop. */
  canAdd: boolean
  /** Show prices and states but no controls (e.g. a draft preview). */
  readOnly?: boolean
  onChange: (quantity: number) => void
}) {
  const onSale = tier.sale_state === 'on_sale'
  const notStarted = tier.sale_state === 'not_started'
  const unavailable = !onSale && !notStarted
  const selected = quantity > 0
  const lowStock =
    tier.remaining != null && tier.remaining > 0 && (tier.low_stock ?? tier.remaining <= LOW_STOCK)

  const lineColour = selected ? 'border-gold' : 'border-border'

  return (
    <li
      aria-disabled={unavailable || undefined}
      className={cn(
        'relative flex min-h-24 rounded-lg border-[1.5px] transition-colors duration-(--pv-color-duration) ease-out-snap',
        selected && 'border-gold bg-stub-selected',
        !selected && !unavailable && 'border-foreground/8 bg-stub',
        unavailable && 'border-foreground/5 bg-stub-soldout',
      )}
    >
      {/* Notches: half circles in the page colour, cut into both sides at mid-height. */}
      {(['left', 'right'] as const).map((side) => (
        <span
          key={side}
          aria-hidden
          className={cn(
            'absolute top-1/2 size-3.5 -translate-y-1/2 rounded-full border-[1.5px] bg-background transition-colors duration-(--pv-color-duration) ease-out-snap',
            side === 'left'
              ? '-left-[8.5px] [clip-path:inset(0_0_0_50%)]'
              : '-right-[8.5px] [clip-path:inset(0_50%_0_0)]',
            lineColour,
          )}
        />
      ))}

      <div className="min-w-0 flex-1 p-4">
        <h3
          className={cn(
            'text-[17px] leading-[1.35] font-semibold',
            unavailable ? 'text-text-soldout' : 'text-foreground',
          )}
        >
          {tier.name}
        </h3>
        <p
          className={cn(
            'mt-1 text-lg leading-[1.2] font-semibold tabular-nums',
            unavailable ? 'text-text-soldout' : 'text-bulb',
          )}
        >
          {formatRupees(tier.price_paise)}
        </p>
        {unavailable ? (
          <p className="mt-1 text-[13px] leading-[1.3] font-medium text-danger">
            {unavailableLabel(tier.sale_state)}
          </p>
        ) : notStarted && tier.sale_starts_at ? (
          <p className="mt-1 text-sm leading-[1.45] text-muted-foreground">
            On sale from {formatWhen(tier.sale_starts_at, timeZone)}
          </p>
        ) : lowStock ? (
          <p className="mt-1 text-sm leading-[1.45] text-urgency">Only {tier.remaining} left</p>
        ) : tier.description ? (
          <p className="mt-1 text-sm leading-[1.45] text-muted-foreground">{tier.description}</p>
        ) : null}
      </div>

      {/* Perforation: 1.5px, 4px dashes with 4px gaps, before the 112px right section. */}
      <span
        aria-hidden
        className={cn(
          'absolute inset-y-0 right-[112px] w-[1.5px] bg-[repeating-linear-gradient(to_bottom,currentColor_0_4px,transparent_4px_8px)] transition-colors duration-(--pv-color-duration) ease-out-snap',
          selected ? 'text-gold' : unavailable ? 'text-foreground/5' : 'text-border',
        )}
      />

      {/* The right padding keeps controls clear of the notch (7px into the stub). */}
      <div className="flex w-[112px] shrink-0 items-center justify-center pr-[7px]">
        {readOnly || unavailable ? null : notStarted ? (
          <p className="text-center text-[13px] leading-[1.3] font-medium text-muted-foreground">
            On sale
            <br />
            {tier.sale_starts_at && (
              <span className="text-foreground">
                {formatDay(tier.sale_starts_at, timeZone)}
                <span className="sr-only">, {formatTime(tier.sale_starts_at, timeZone)}</span>
              </span>
            )}
          </p>
        ) : quantity === 0 ? (
          <button
            type="button"
            aria-label={`Add ${tier.name} ticket`}
            disabled={!canAdd}
            onClick={() => onChange(1)}
            className="relative h-9 press rounded-full border-[1.5px] border-gold-text px-[18px] text-[13px] font-medium text-gold-text before:absolute before:-inset-1 hover:bg-gold/10 focus-visible:ring-3 focus-visible:ring-gold/50 focus-visible:outline-none disabled:opacity-50"
          >
            Add
          </button>
        ) : (
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label={`Remove one ${tier.name} ticket`}
              onClick={() => onChange(quantity - 1)}
              className="relative grid size-8 press place-items-center rounded-full border-[1.5px] border-gold-text text-gold-text before:absolute before:-inset-1.5 hover:bg-gold/10 focus-visible:ring-3 focus-visible:ring-gold/50 focus-visible:outline-none"
            >
              <Minus className="size-4" />
            </button>
            <span
              aria-live="polite"
              aria-label={`${quantity} ${tier.name}`}
              className="min-w-6 text-center text-[17px] leading-[1.35] font-semibold text-foreground tabular-nums"
            >
              {quantity}
            </span>
            <button
              type="button"
              aria-label={`Add one more ${tier.name} ticket`}
              disabled={!canAdd}
              onClick={() => onChange(quantity + 1)}
              className="relative grid size-8 press place-items-center rounded-full bg-gold text-on-gold before:absolute before:-inset-1.5 hover:bg-gold/88 focus-visible:ring-3 focus-visible:ring-gold/50 focus-visible:outline-none disabled:opacity-50"
            >
              <Plus className="size-4" />
            </button>
          </div>
        )}
      </div>
    </li>
  )
}
