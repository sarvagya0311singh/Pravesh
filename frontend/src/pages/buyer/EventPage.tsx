import { useState } from 'react'
import { CircleSlash, Clock, Eye, MapPin } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import { BookCta } from '@/components/buyer/BookCta'
import { DateStub } from '@/components/buyer/DateStub'
import { EventHero } from '@/components/buyer/EventHero'
import { SiteHeader } from '@/components/buyer/SiteHeader'
import { TicketStub } from '@/components/buyer/TicketStub'
import { Button, buttonVariants } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { usePublicEvent } from '@/hooks/useCatalogue'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { ApiError } from '@/lib/api'
import { mapsUrl, type PublicEvent } from '@/lib/catalogue'
import { formatDay, formatTime, formatWhen, sameDay } from '@/lib/datetime'
import { formatRupees } from '@/lib/money'
import {
  announcement,
  canAdd,
  fromSearchParams,
  MAX_PER_ORDER,
  setQuantity,
  toSearchParams,
  totalPaise,
  totalTickets,
  type Selection,
} from '@/lib/selection'
import { NotFoundPage } from '@/pages/buyer/NotFoundPage'

/** "Sat, 24 Jan · 8:00 PM IST", then when it ends ("Until 11:00 PM" or another day). */
function WhenLine({ event }: { event: PublicEvent }) {
  const { starts_at, ends_at, timezone } = event
  const until = sameDay(starts_at, ends_at, timezone)
    ? formatTime(ends_at, timezone, false)
    : `${formatDay(ends_at, timezone)}, ${formatTime(ends_at, timezone, false)}`
  return (
    <>
      <p className="mt-1 text-base leading-[1.5] text-text-secondary">
        {formatWhen(starts_at, timezone)}
      </p>
      <p className="text-sm leading-[1.45] text-muted-foreground">Until {until}</p>
    </>
  )
}

function Notice({
  tone,
  icon,
  title,
  children,
}: {
  tone: 'danger' | 'neutral'
  icon: React.ReactNode
  title: string
  children?: React.ReactNode
}) {
  return (
    <div role="status" className="flex gap-3 rounded-lg border border-border bg-card p-4">
      <span aria-hidden className={tone === 'danger' ? 'text-danger' : 'text-muted-foreground'}>
        {icon}
      </span>
      <div>
        <p
          className={
            tone === 'danger'
              ? 'leading-[1.35] font-semibold text-danger'
              : 'leading-[1.35] font-semibold text-foreground'
          }
        >
          {title}
        </p>
        {children && (
          <div className="mt-1 text-sm leading-[1.45] text-muted-foreground">{children}</div>
        )}
      </div>
    </div>
  )
}

function LoadingState() {
  return (
    <main className="min-h-dvh">
      <div aria-hidden className="h-[316px] bg-hero" />
      <p role="status" className="px-5 pt-6 text-muted-foreground">
        Opening the event…
      </p>
    </main>
  )
}

function EventView({ event }: { event: PublicEvent }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  // A selection carried back from /login arrives in the URL; after that it lives in state.
  const [picked, setPicked] = useState<Selection | null>(null)
  const selection = picked ?? fromSearchParams(params, event.tiers)

  const cancelled = event.status === 'cancelled'
  const bookable = !cancelled && !event.has_ended
  const atLimit = totalTickets(selection) >= MAX_PER_ORDER
  const sharePath = `/e/${event.slug}`

  function book() {
    const query = toSearchParams(selection).toString()
    if (!user) {
      void navigate('/login', { state: { from: `${sharePath}?${query}` } })
    } else {
      void navigate(`/checkout?event=${encodeURIComponent(event.slug)}&${query}`)
    }
  }

  const cta = (
    <BookCta
      selection={selection}
      tiers={event.tiers}
      onBook={book}
      blockedLabel={event.is_preview ? 'Booking opens once published' : undefined}
    />
  )

  return (
    <div className="min-h-dvh">
      <SiteHeader className="max-lg:hidden" />
      <div className="mx-auto lg:max-w-[1120px] lg:px-5 lg:pt-6">
        <EventHero
          title={event.title}
          category={event.category}
          venueName={event.venue_name}
          description={event.description}
          coverUrl={event.cover_url}
          sharePath={sharePath}
        />

        <div
          className={
            bookable
              ? 'mx-auto max-w-[640px] px-5 pt-6 pb-[calc(120px+env(safe-area-inset-bottom))] lg:grid lg:max-w-none lg:grid-cols-[minmax(0,1fr)_360px] lg:gap-12 lg:px-0 lg:pt-8 lg:pb-16'
              : 'mx-auto max-w-[640px] px-5 pt-6 pb-16 lg:max-w-[760px] lg:px-0 lg:pt-8'
          }
        >
          <main className="min-w-0">
            <div className="flex items-start gap-4">
              <DateStub utc={event.starts_at} timeZone={event.timezone} />
              <div className="min-w-0">
                <h1 className="font-display text-[28px] leading-[1.15] font-bold tracking-[-0.005em] text-balance text-foreground md:text-[36px]">
                  {event.title}
                </h1>
                <WhenLine event={event} />
              </div>
            </div>

            {event.venue_name && (
              <a
                href={mapsUrl(event)}
                target="_blank"
                rel="noopener noreferrer"
                className="group mt-4 flex min-h-11 press items-start gap-3 rounded-lg py-2"
              >
                <MapPin aria-hidden className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
                <span className="min-w-0">
                  <span className="block leading-[1.35] font-semibold text-foreground">
                    {event.venue_name}
                  </span>
                  <span className="block text-sm leading-[1.45] text-text-secondary">
                    {[event.venue_address, event.city].filter(Boolean).join(', ')}
                  </span>
                  <span className="mt-1 block text-sm font-medium text-gold-text group-hover:underline">
                    Open in Google Maps
                    <span className="sr-only"> (opens in a new tab)</span>
                  </span>
                </span>
              </a>
            )}

            <div className="mt-6 flex flex-col gap-3 empty:hidden">
              {event.is_preview && (
                <Notice
                  tone="neutral"
                  icon={<Eye className="size-5" />}
                  title="Preview of your draft"
                >
                  Buyers can't see this page until you publish the event.{' '}
                  <Link to="/organiser" className="font-medium text-gold-text hover:underline">
                    Back to your events
                  </Link>
                </Notice>
              )}
              {cancelled && (
                <Notice
                  tone="danger"
                  icon={<CircleSlash className="size-5" />}
                  title="This event was cancelled"
                >
                  Tickets are no longer on sale.
                </Notice>
              )}
              {!cancelled && event.has_ended && (
                <Notice
                  tone="neutral"
                  icon={<Clock className="size-5" />}
                  title="This event has ended"
                >
                  <Link to="/" className="font-medium text-gold-text hover:underline">
                    See what's on next
                  </Link>
                </Notice>
              )}
            </div>

            {event.description && (
              <section className="mt-8">
                <h2 className="text-xl leading-[1.3] font-semibold">About</h2>
                <p className="mt-3 max-w-[68ch] text-base leading-[1.5] whitespace-pre-line text-text-secondary">
                  {event.description}
                </p>
              </section>
            )}

            {bookable && (
              <section className="mt-8" aria-labelledby="tickets-heading">
                <h2 id="tickets-heading" className="text-xl leading-[1.3] font-semibold">
                  Tickets
                </h2>
                {event.tiers.length === 0 ? (
                  <p className="mt-3 text-muted-foreground">Tickets aren't on sale yet.</p>
                ) : (
                  <ul className="mt-4 flex flex-col gap-3">
                    {event.tiers.map((tier) => (
                      <TicketStub
                        key={tier.id}
                        tier={tier}
                        timeZone={event.timezone}
                        quantity={selection[tier.id] ?? 0}
                        canAdd={canAdd(selection, tier)}
                        readOnly={event.is_preview}
                        onChange={(n) => setPicked(setQuantity(selection, tier, n))}
                      />
                    ))}
                  </ul>
                )}
                <p
                  aria-live="polite"
                  className="mt-3 min-h-[1lh] text-xs leading-[1.35] font-medium text-muted-foreground"
                >
                  {atLimit ? `You can book up to ${MAX_PER_ORDER} tickets in one order.` : ''}
                </p>
              </section>
            )}
          </main>

          {bookable && (
            <aside className="max-lg:hidden" aria-label="Your tickets">
              <div className="sticky top-6 rounded-lg border border-border bg-card p-5">
                <h2 className="text-xl leading-[1.3] font-semibold">Your tickets</h2>
                {totalTickets(selection) === 0 ? (
                  <p className="mt-2 text-sm leading-[1.45] text-muted-foreground">
                    Choose up to {MAX_PER_ORDER} tickets.
                  </p>
                ) : (
                  <dl className="mt-3 flex flex-col gap-2 text-sm leading-[1.45]">
                    {event.tiers
                      .filter((t) => selection[t.id])
                      .map((t) => (
                        <div key={t.id} className="flex justify-between gap-3">
                          <dt className="text-text-secondary">
                            {selection[t.id]} × {t.name}
                          </dt>
                          <dd className="text-foreground tabular-nums">
                            {formatRupees(selection[t.id] * t.price_paise)}
                          </dd>
                        </div>
                      ))}
                    <div className="flex justify-between gap-3 border-t border-border pt-2 font-semibold">
                      <dt>Total</dt>
                      <dd className="text-bulb tabular-nums">
                        {formatRupees(totalPaise(selection, event.tiers))}
                      </dd>
                    </div>
                  </dl>
                )}
                <div className="mt-4">{cta}</div>
              </div>
            </aside>
          )}
        </div>
      </div>

      {bookable && (
        <div className="fixed inset-x-0 bottom-0 z-20 border-t border-gold/25 bg-bar px-5 pt-3 pb-[calc(12px+env(safe-area-inset-bottom))] lg:hidden">
          <div className="mx-auto max-w-[600px]">{cta}</div>
        </div>
      )}
      <p className="sr-only" aria-live="polite">
        {bookable ? announcement(selection, event.tiers) : ''}
      </p>
    </div>
  )
}

/** /e/:slug, the public event page (D-031, DESIGN.md reference screen). */
export function EventPage() {
  const { slug = '' } = useParams()
  const query = usePublicEvent(slug)
  useDocumentTitle(query.data?.title ?? (query.isError ? 'Event not found' : null))

  if (query.isPending) return <LoadingState />
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) return <NotFoundPage />
    return (
      <main className="flex min-h-dvh items-center justify-center px-5">
        <div className="w-full max-w-[400px] rounded-lg border border-border bg-card p-6">
          <h1 className="text-xl leading-[1.3] font-semibold">We couldn't load this event</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Check your connection, then try again.
          </p>
          <Button className="mt-6 w-full" onClick={() => void query.refetch()}>
            Try again
          </Button>
          <Link to="/" className={buttonVariants({ variant: 'ghost', className: 'mt-2 w-full' })}>
            See what's on
          </Link>
        </div>
      </main>
    )
  }
  return <EventView key={query.data.slug} event={query.data} />
}
