import { Link } from 'react-router'

import { DateStub } from '@/components/buyer/DateStub'
import type { PublicEventCard } from '@/lib/catalogue'
import { formatDay, formatWhen } from '@/lib/datetime'
import { CATEGORY_LABEL } from '@/lib/events'
import { formatRupees } from '@/lib/money'

/** A small, static marquee for events without a cover (no twinkle: one ambient animation). */
function MiniMarquee({ label }: { label: string }) {
  return (
    <div aria-hidden className="absolute inset-0 bg-hero">
      <svg viewBox="0 0 320 180" preserveAspectRatio="none" className="absolute inset-0 size-full">
        <polygon points="0,0 40,0 150,140 104,146" className="fill-gold/8" />
        <polygon points="320,0 280,0 170,140 216,146" className="fill-gold/7" />
      </svg>
      <div className="absolute inset-x-0 bottom-0 h-6 border-t-2 border-gold bg-curtain" />
      <div className="absolute top-1/2 left-1/2 flex h-14 w-40 -translate-x-1/2 -translate-y-[60%] items-center justify-center rounded-sm border-2 border-gold bg-background/70">
        <div className="absolute inset-x-2 -top-[3.5px] flex justify-between">
          {Array.from({ length: 11 }, (_, i) => (
            <span key={i} className="size-[5px] rounded-full bg-bulb" />
          ))}
        </div>
        <span className="font-display text-lg text-foreground italic">{label}</span>
        <div className="absolute inset-x-2 -bottom-[3.5px] flex justify-between">
          {Array.from({ length: 11 }, (_, i) => (
            <span key={i} className="size-[5px] rounded-full bg-bulb" />
          ))}
        </div>
      </div>
    </div>
  )
}

function PriceLine({ event }: { event: PublicEventCard }) {
  if (event.price_from_paise != null) {
    return (
      <p className="mt-2 text-sm text-text-secondary">
        From{' '}
        <span className="text-lg leading-[1.2] font-semibold text-bulb tabular-nums">
          {formatRupees(event.price_from_paise)}
        </span>
      </p>
    )
  }
  if (event.sale_opens_at) {
    return (
      <p className="mt-2 text-sm text-muted-foreground">
        On sale from {formatDay(event.sale_opens_at, event.timezone)}
      </p>
    )
  }
  return <p className="mt-2 text-sm text-muted-foreground">Ticket sales have closed</p>
}

/** A calm poster card for the Discover list (DESIGN.md "Buyer pages"). */
export function EventCard({ event }: { event: PublicEventCard }) {
  return (
    <li>
      <Link to={`/e/${event.slug}`} className="group block press rounded-lg">
        <div className="relative aspect-[16/9] overflow-hidden rounded-lg border border-border bg-hero">
          {event.cover_url ? (
            <img
              src={event.cover_url}
              alt=""
              loading="lazy"
              decoding="async"
              className="absolute inset-0 size-full object-cover"
            />
          ) : (
            <MiniMarquee label={CATEGORY_LABEL[event.category]} />
          )}
        </div>
        <div className="mt-3 flex items-start gap-3">
          <DateStub utc={event.starts_at} timeZone={event.timezone} />
          <div className="min-w-0">
            <h3 className="line-clamp-2 font-display text-[28px] leading-[1.15] font-bold tracking-[-0.005em] text-foreground group-hover:text-gold-text">
              {event.title}
            </h3>
            <p className="mt-1 text-sm leading-[1.45] text-text-secondary">
              {formatWhen(event.starts_at, event.timezone)}
            </p>
            {/* At most two lines (D-082): a long venue is cut short, the city always shows. */}
            <p className="flex min-w-0 items-end text-sm leading-[1.45] text-muted-foreground">
              {event.venue_name && (
                <span className="line-clamp-2 min-w-0 [overflow-wrap:anywhere]">
                  {event.venue_name}
                </span>
              )}
              {event.city && (
                // Never shrinks for the venue; only an absurdly long city wraps, within half the row.
                <span className="max-w-1/2 shrink-0 [overflow-wrap:anywhere]">
                  {event.venue_name ? '\u00a0· ' : ''}
                  {event.city}
                </span>
              )}
            </p>
            <PriceLine event={event} />
          </div>
        </div>
      </Link>
    </li>
  )
}
