import { ArrowLeft, Info } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { DateStub } from '@/components/buyer/DateStub'
import { SiteHeader } from '@/components/buyer/SiteHeader'
import { buttonVariants } from '@/components/ui/button'
import { usePublicEvent } from '@/hooks/useCatalogue'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { formatWhen } from '@/lib/datetime'
import { formatRupees } from '@/lib/money'
import { fromSearchParams, toSearchParams, totalPaise, totalTickets } from '@/lib/selection'

/**
 * /checkout?event=<slug>&t=<tier>:<n>: a placeholder that shows the selection and total.
 * Holds and payment arrive with Milestone 5 (D-031).
 */
export function CheckoutPage() {
  useDocumentTitle('Checkout')
  const [params] = useSearchParams()
  const slug = params.get('event') ?? ''
  const query = usePublicEvent(slug)

  if (!slug || query.isError) {
    return (
      <Shell>
        <h1 className="text-[28px] leading-[1.2] font-semibold">Nothing to check out</h1>
        <p className="mt-2 text-text-secondary">
          We couldn't find the event for this checkout. Choose your tickets again.
        </p>
        <Link to="/" className={buttonVariants({ size: 'lg', className: 'mt-6' })}>
          See what's on
        </Link>
      </Shell>
    )
  }
  if (query.isPending) {
    return (
      <Shell>
        <p role="status" className="text-muted-foreground">
          Loading your selection…
        </p>
      </Shell>
    )
  }

  const event = query.data
  const selection = fromSearchParams(params, event.tiers)
  const count = totalTickets(selection)
  const back = `/e/${event.slug}?${toSearchParams(selection).toString()}`

  return (
    <Shell>
      <Link
        to={back}
        className="-ml-2 inline-flex min-h-11 press items-center gap-1 rounded-lg px-2 text-sm font-medium text-text-secondary hover:text-foreground"
      >
        <ArrowLeft aria-hidden className="size-4" />
        Back to event
      </Link>
      <h1 className="mt-2 text-[28px] leading-[1.2] font-semibold">Checkout</h1>

      <section className="mt-6 rounded-lg border border-border bg-card p-5">
        <div className="flex items-start gap-4">
          <DateStub utc={event.starts_at} timeZone={event.timezone} />
          <div className="min-w-0">
            <h2 className="font-display text-[28px] leading-[1.15] font-bold text-balance">
              {event.title}
            </h2>
            <p className="mt-1 text-sm text-text-secondary">
              {formatWhen(event.starts_at, event.timezone)}
            </p>
            {event.venue_name && (
              <p className="text-sm text-muted-foreground">
                {[event.venue_name, event.city].filter(Boolean).join(' · ')}
              </p>
            )}
          </div>
        </div>

        {count === 0 ? (
          <p className="mt-6 text-text-secondary">
            These tickets aren't available any more.{' '}
            <Link to={`/e/${event.slug}`} className="font-medium text-gold-text hover:underline">
              Choose tickets again
            </Link>
          </p>
        ) : (
          <dl className="mt-6 flex flex-col gap-2 border-t border-border pt-4">
            {event.tiers
              .filter((t) => selection[t.id])
              .map((t) => (
                <div key={t.id} className="flex justify-between gap-3">
                  <dt className="text-text-secondary">
                    {selection[t.id]} × {t.name}
                  </dt>
                  <dd className="tabular-nums">{formatRupees(selection[t.id] * t.price_paise)}</dd>
                </div>
              ))}
            <div className="mt-2 flex items-baseline justify-between gap-3 border-t border-border pt-3">
              <dt className="font-semibold">
                Total for {count} {count === 1 ? 'ticket' : 'tickets'}
              </dt>
              <dd className="text-lg leading-[1.2] font-semibold text-bulb tabular-nums">
                {formatRupees(totalPaise(selection, event.tiers))}
              </dd>
            </div>
          </dl>
        )}
      </section>

      <div role="status" className="mt-4 flex gap-3 rounded-lg border border-border bg-card p-4">
        <Info aria-hidden className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
        <div>
          <p className="font-semibold">Checkout opens in the next update</p>
          <p className="mt-1 text-sm text-muted-foreground">
            You can't pay yet, and nothing has been charged. Your selection is kept in this page's
            link.
          </p>
        </div>
      </div>
    </Shell>
  )
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[640px] px-5 pt-6 pb-16">{children}</main>
    </div>
  )
}
