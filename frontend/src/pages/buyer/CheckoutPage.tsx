import { useEffect, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ArrowLeft, Clock, Info, LoaderCircle, Ticket, TimerOff } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { DateStub } from '@/components/buyer/DateStub'
import { Notice } from '@/components/buyer/Notice'
import { SiteHeader } from '@/components/buyer/SiteHeader'
import { Button, buttonVariants } from '@/components/ui/button'
import { usePublicEvent } from '@/hooks/useCatalogue'
import { useCountdown } from '@/hooks/useCountdown'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { ApiError } from '@/lib/api'
import {
  cancelOrder,
  clearHoldKey,
  clockOffset,
  createHold,
  formatCountdown,
  getOrder,
  getQuote,
  holdKeyFor,
  msLeft,
  requestedItems,
  spokenCountdown,
  URGENT_MS,
  type CheckoutBody,
  type Line,
  type Order,
  type Quote,
} from '@/lib/checkout'
import { formatWhen } from '@/lib/datetime'
import { errorMessage } from '@/lib/errors'
import { formatRupees } from '@/lib/money'
import { cn } from '@/lib/utils'

/**
 * /checkout (D-036).
 * - ?event=<slug>&t=<tier>:<n>: the selection. Prices come from the server (quote), a promo
 *   code can be applied, and "Reserve tickets" creates the hold.
 * - ?order=<id>: a hold. Shows the countdown (server time), the locked totals, Pay and
 *   Cancel; when time runs out, the seats are released and the buyer can try again.
 */
export function CheckoutPage() {
  useDocumentTitle('Checkout')
  const [params] = useSearchParams()
  const orderId = params.get('order')
  return orderId ? <OrderView key={orderId} id={orderId} /> : <SelectionView />
}

// --- Selection: quote, promo, reserve ------------------------------------------------------

/** Where each problem goes: next to a tier, under the list, under the promo field, or on top. */
interface Problems {
  tiers: Record<string, string>
  items?: string
  promo?: string
  general?: string
  heldOrderId?: string
}

function problemsFrom(err: unknown): Problems {
  if (!err) return { tiers: {} }
  if (!(err instanceof ApiError)) return { tiers: {}, general: errorMessage(err) ?? undefined }
  const { items, promo_code, idempotency_key, ...rest } = err.fields
  const tiers = Object.fromEntries(
    Object.entries(rest).filter(([k]) => !['event_slug', 'quantity'].includes(k)),
  )
  const heldOrderId = typeof err.body.order_id === 'string' ? err.body.order_id : undefined
  const hasFields = Object.keys(err.fields).length > 0
  return {
    tiers,
    items: items ?? rest.quantity,
    promo: promo_code,
    general: hasFields ? idempotency_key : err.message,
    heldOrderId,
  }
}

function SelectionView() {
  const [params] = useSearchParams()
  const slug = params.get('event') ?? ''
  const query = usePublicEvent(slug)
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [applied, setApplied] = useState<string | null>(null)
  const [promoInput, setPromoInput] = useState('')
  const [promoOpen, setPromoOpen] = useState(false)

  const event = query.data
  const items = event ? requestedItems(params, event.tiers) : []
  const body = (promo: string | null): CheckoutBody => ({
    event_slug: slug,
    items,
    promo_code: promo,
  })
  const itemsKey = items.map((i) => `${i.tier_id}:${i.quantity}`).join(',')

  const quote = useQuery({
    queryKey: ['quote', slug, itemsKey, applied],
    queryFn: () => getQuote(body(applied)),
    enabled: items.length > 0,
    retry: false,
    staleTime: 15_000,
  })

  const applyPromo = useMutation({
    mutationFn: (code: string) => getQuote(body(code)),
    onSuccess: (q) => {
      queryClient.setQueryData(['quote', slug, itemsKey, q.promo_code], q)
      setApplied(q.promo_code)
    },
  })

  const reserve = useMutation({
    mutationFn: () => {
      const b = body(applied)
      // Same selection, same key: a retry after a lost answer gets the same hold back.
      return createHold(b, holdKeyFor(b)).then((order) => {
        clearHoldKey(b)
        return order
      })
    },
    onSuccess: (order) => {
      queryClient.setQueryData(['order', order.id], withOffset(order))
      void queryClient.invalidateQueries({ queryKey: ['public-event', slug] })
      void navigate(`/checkout?order=${order.id}`, { replace: true })
    },
    onError: () => {
      // Seats may have moved; refresh what the event page shows.
      void queryClient.invalidateQueries({ queryKey: ['public-event', slug] })
    },
  })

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
  if (query.isPending || !event) return <Loading label="Loading your selection…" />

  const back = `/e/${event.slug}?${new URLSearchParams(
    items.map((i) => ['t', `${i.tier_id}:${i.quantity}`]),
  ).toString()}`

  // The latest problem wins: a failed reserve, else the quote's.
  const problems = problemsFrom(reserve.error ?? (quote.isError ? quote.error : null))
  const promoProblem = applyPromo.error
    ? (problemsFrom(applyPromo.error).promo ?? errorMessage(applyPromo.error))
    : problems.promo

  // Until the quote arrives, show the page's prices; the quote replaces them.
  const lines: Line[] =
    quote.data?.items ??
    items.map((i) => {
      const tier = event.tiers.find((t) => t.id === i.tier_id)!
      return {
        tier_id: i.tier_id,
        tier_name: tier.name,
        quantity: i.quantity,
        unit_price_paise: tier.price_paise,
        line_total_paise: i.quantity * tier.price_paise,
      }
    })
  const count = lines.reduce((n, l) => n + l.quantity, 0)
  const totals: Pick<Quote, 'subtotal_paise' | 'discount_paise' | 'total_paise'> = quote.data ?? {
    subtotal_paise: lines.reduce((n, l) => n + l.line_total_paise, 0),
    discount_paise: 0,
    total_paise: lines.reduce((n, l) => n + l.line_total_paise, 0),
  }

  function onApply(e: FormEvent) {
    e.preventDefault()
    const code = promoInput.trim().toUpperCase()
    if (!code) return
    applyPromo.mutate(code)
  }

  function removePromo() {
    applyPromo.reset()
    setApplied(null)
    setPromoInput('')
  }

  return (
    <Shell>
      <BackLink to={back}>Back to event</BackLink>
      <h1 className="mt-2 text-[28px] leading-[1.2] font-semibold">Checkout</h1>

      <section className="mt-6 rounded-lg border border-border bg-card p-5">
        <EventSummary
          title={event.title}
          startsAt={event.starts_at}
          timeZone={event.timezone}
          venue={[event.venue_name, event.city].filter(Boolean).join(' · ')}
        />

        {items.length === 0 ? (
          <p className="mt-6 text-text-secondary">
            These tickets aren't available any more.{' '}
            <Link to={`/e/${event.slug}`} className="font-medium text-gold-text hover:underline">
              Choose tickets again
            </Link>
          </p>
        ) : (
          <>
            <Lines lines={lines} problems={problems.tiers} />
            {problems.items && (
              <p role="alert" className="mt-2 text-sm leading-[1.45] text-danger">
                {problems.items}
              </p>
            )}

            <div className="mt-4 border-t border-border pt-4">
              {applied ? (
                <div className="flex items-center justify-between gap-3 text-sm">
                  <p className="text-text-secondary">
                    Code <span className="font-semibold text-foreground">{applied}</span> applied
                  </p>
                  <button
                    type="button"
                    onClick={removePromo}
                    className="min-h-11 press rounded-lg px-2 font-medium text-gold-text hover:underline"
                  >
                    Remove
                  </button>
                </div>
              ) : promoOpen ? (
                <form noValidate onSubmit={onApply} className="flex flex-col gap-1.5">
                  <label htmlFor="promo" className="text-sm font-medium text-text-secondary">
                    Promo code
                  </label>
                  <div className="flex gap-2">
                    <input
                      id="promo"
                      name="promo_code"
                      autoComplete="off"
                      autoCapitalize="characters"
                      spellCheck={false}
                      maxLength={20}
                      value={promoInput}
                      onChange={(e) => {
                        setPromoInput(e.target.value)
                        if (applyPromo.isError) applyPromo.reset()
                      }}
                      aria-invalid={promoProblem ? true : undefined}
                      aria-describedby={promoProblem ? 'promo-error' : undefined}
                      className={cn(
                        'bg-raised h-12 min-w-0 flex-1 rounded-xl border px-4 text-base uppercase placeholder:text-muted-foreground placeholder:normal-case focus-visible:border-gold focus-visible:ring-3 focus-visible:ring-gold/30 focus-visible:outline-none',
                        promoProblem ? 'border-danger' : 'border-border',
                      )}
                      placeholder="e.g. EARLYBIRD"
                    />
                    <Button
                      type="submit"
                      variant="secondary"
                      size="lg"
                      disabled={applyPromo.isPending || !promoInput.trim()}
                    >
                      {applyPromo.isPending ? 'Checking…' : 'Apply'}
                    </Button>
                  </div>
                  {promoProblem && (
                    <p id="promo-error" role="alert" className="text-sm leading-[1.45] text-danger">
                      {promoProblem}
                    </p>
                  )}
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => setPromoOpen(true)}
                  className="-ml-2 min-h-11 press rounded-lg px-2 text-sm font-medium text-gold-text hover:underline"
                >
                  Have a promo code?
                </button>
              )}
            </div>

            <Totals count={count} promo={applied} {...totals} />
          </>
        )}
      </section>

      {problems.heldOrderId ? (
        <div className="mt-4">
          <Notice
            tone="neutral"
            icon={<Clock className="size-5" />}
            title="You already have seats on hold"
          >
            You can only hold one order per event at a time.{' '}
            <Link
              to={`/checkout?order=${problems.heldOrderId}`}
              className="font-medium text-gold-text hover:underline"
            >
              Go to your held order
            </Link>
          </Notice>
        </div>
      ) : (
        problems.general && (
          <div className="mt-4">
            <Notice
              tone="danger"
              icon={<AlertTriangle className="size-5" />}
              title={problems.general}
            >
              {reserve.isError &&
                !(reserve.error instanceof ApiError) &&
                'Your selection is kept. Try again.'}
            </Notice>
          </div>
        )
      )}

      {items.length > 0 && (
        <div className="mt-6">
          <button
            type="button"
            onClick={() => reserve.mutate()}
            disabled={reserve.isPending}
            aria-disabled={reserve.isPending || undefined}
            className="flex h-14 w-full press items-center justify-center gap-2 rounded-xl bg-gold px-5 text-base font-semibold text-on-gold hover:bg-gold/88 focus-visible:ring-3 focus-visible:ring-gold/50 focus-visible:outline-none disabled:pointer-events-none"
          >
            {reserve.isPending ? (
              <>
                <LoaderCircle aria-hidden className="size-5 animate-spin" />
                Holding your seats…
              </>
            ) : (
              `Reserve ${count === 1 ? 'ticket' : 'tickets'}`
            )}
          </button>
          <p className="mt-2 text-center text-xs leading-[1.35] font-medium text-muted-foreground">
            We hold your seats for 10 minutes while you pay
          </p>
        </div>
      )}
    </Shell>
  )
}

// --- Hold: countdown, pay, cancel, expiry --------------------------------------------------

interface HeldOrder {
  order: Order
  /** Server clock minus this device's clock when the order arrived. */
  offset: number
}

function withOffset(order: Order): HeldOrder {
  return { order, offset: clockOffset(order.server_now) }
}

function OrderView({ id }: { id: string }) {
  const queryClient = useQueryClient()
  const [payNote, setPayNote] = useState(false)

  const query = useQuery({
    queryKey: ['order', id],
    queryFn: async ({ signal }) => withOffset(await getOrder(id, signal)),
    retry: false,
    // Once the timer reads 0, keep asking until the server has released the seats (its
    // clock may be a moment behind ours, and it releases on read).
    refetchInterval: (q) => {
      const held = q.state.data
      return held?.order.status === 'pending_payment' &&
        msLeft(held.order.hold_expires_at, held.offset) === 0
        ? 2_000
        : false
    },
  })
  const order = query.data?.order
  const pending = order?.status === 'pending_payment'
  const left = useCountdown(pending ? order.hold_expires_at : null, query.data?.offset ?? 0)
  const timeUp = pending && left === 0

  // When the timer runs out, ask the server (it releases the seats on read), and refresh
  // the event page's seat counts.
  const { refetch } = query
  const slug = order?.event?.slug
  useEffect(() => {
    if (!timeUp) return
    void refetch()
  }, [timeUp, refetch])
  const released = order?.status === 'expired'
  useEffect(() => {
    if (released && slug) void queryClient.invalidateQueries({ queryKey: ['public-event', slug] })
  }, [released, slug, queryClient])

  const cancel = useMutation({
    mutationFn: () => cancelOrder(id),
    onSuccess: (o) => {
      queryClient.setQueryData(['order', id], withOffset(o))
      void queryClient.invalidateQueries({ queryKey: ['my-orders'] })
      if (o.event) void queryClient.invalidateQueries({ queryKey: ['public-event', o.event.slug] })
    },
  })

  if (query.isPending) return <Loading label="Loading your order…" />
  if (query.isError || !order) {
    const missing = query.error instanceof ApiError && query.error.status === 404
    return (
      <Shell>
        <h1 className="text-[28px] leading-[1.2] font-semibold">
          {missing ? 'Order not found' : "We couldn't load your order"}
        </h1>
        <p className="mt-2 text-text-secondary">
          {missing
            ? 'This order doesn’t exist or belongs to another account.'
            : 'Check your connection, then try again.'}
        </p>
        <div className="mt-6 flex flex-wrap gap-2">
          {!missing && (
            <Button size="lg" onClick={() => void query.refetch()}>
              Try again
            </Button>
          )}
          <Link
            to="/"
            className={buttonVariants({ size: 'lg', variant: missing ? 'default' : 'ghost' })}
          >
            See what's on
          </Link>
        </div>
      </Shell>
    )
  }

  const expired = order.status === 'expired' || timeUp
  const ev = order.event
  const retryParams = new URLSearchParams([
    ...(ev ? [['event', ev.slug]] : []),
    ...order.items.filter((i) => i.tier_id).map((i) => ['t', `${i.tier_id}:${i.quantity}`]),
  ])
  const tryAgain = `/checkout?${retryParams.toString()}`
  const urgent = left <= URGENT_MS

  return (
    <Shell>
      {ev && <BackLink to={`/e/${ev.slug}`}>Back to event</BackLink>}
      <h1 className="mt-2 text-[28px] leading-[1.2] font-semibold">
        {pending && !timeUp ? 'Your seats are held' : 'Your order'}
      </h1>

      {pending && !timeUp && (
        <div
          className={cn(
            'mt-6 flex items-center justify-between gap-4 rounded-lg border p-5 transition-colors duration-(--pv-color-duration)',
            urgent ? 'border-urgency/40 bg-urgency/8' : 'border-border bg-card',
          )}
        >
          <div>
            <p className="font-semibold">Hold ends in</p>
            <p className="mt-1 text-sm leading-[1.45] text-muted-foreground">
              Pay before the timer runs out to keep these seats.
            </p>
          </div>
          <p
            role="timer"
            aria-label={`Hold ends in ${spokenCountdown(left)}`}
            className={cn(
              'font-display text-[40px] leading-none font-bold tabular-nums',
              urgent ? 'text-urgency' : 'text-bulb',
            )}
          >
            {formatCountdown(left)}
          </p>
        </div>
      )}
      {pending && !timeUp && <MinuteAnnouncer ms={left} />}

      {expired && (
        <div className="mt-6">
          <Notice
            tone="urgent"
            icon={<TimerOff className="size-5" />}
            title="Your hold expired, so your seats were released"
          >
            Add tickets again to continue. Nothing was charged.
          </Notice>
          <Link to={tryAgain} className={buttonVariants({ size: 'lg', className: 'mt-4 w-full' })}>
            Try again
          </Link>
        </div>
      )}

      {order.status === 'cancelled' && (
        <div className="mt-6">
          <Notice tone="neutral" icon={<Ticket className="size-5" />} title="Order cancelled">
            Your seats were released and nothing was charged.
          </Notice>
          {ev && (
            <Link
              to={`/e/${ev.slug}`}
              className={buttonVariants({
                size: 'lg',
                variant: 'secondary',
                className: 'mt-4 w-full',
              })}
            >
              Choose tickets again
            </Link>
          )}
        </div>
      )}

      <section className="mt-6 rounded-lg border border-border bg-card p-5">
        {ev && (
          <EventSummary
            title={ev.title}
            startsAt={ev.starts_at}
            timeZone={ev.timezone}
            venue={[ev.venue_name, ev.city].filter(Boolean).join(' · ')}
          />
        )}
        <Lines lines={order.items} problems={{}} />
        <Totals
          count={order.ticket_count}
          promo={order.promo_code}
          subtotal_paise={order.subtotal_paise}
          discount_paise={order.discount_paise}
          total_paise={order.total_paise}
        />
      </section>

      {pending && !timeUp && (
        <div className="mt-6 flex flex-col gap-3">
          <Button size="lg" className="h-14 rounded-xl text-base" onClick={() => setPayNote(true)}>
            Pay {formatRupees(order.total_paise)}
          </Button>
          {payNote && (
            <Notice
              tone="neutral"
              icon={<Info className="size-5" />}
              title="Payment arrives in the next update"
            >
              Nothing has been charged. Your seats stay held until the timer runs out.
            </Notice>
          )}
          <Button
            variant="ghost"
            size="lg"
            disabled={cancel.isPending}
            onClick={() => cancel.mutate()}
          >
            {cancel.isPending ? 'Releasing seats…' : 'Cancel and release seats'}
          </Button>
          {cancel.isError && (
            <p role="alert" className="text-center text-sm text-danger">
              {errorMessage(cancel.error)}
            </p>
          )}
        </div>
      )}

      {order.status === 'paid' && (
        <div className="mt-6">
          <Notice tone="neutral" icon={<Ticket className="size-5" />} title="Paid">
            Your tickets are confirmed.
          </Notice>
        </div>
      )}
    </Shell>
  )
}

/** Tells screen readers the time left once a minute (not every second). */
function MinuteAnnouncer({ ms }: { ms: number }) {
  const minutes = Math.ceil(ms / 60_000)
  return (
    <p className="sr-only" aria-live="polite">
      {minutes <= 5 ? `${minutes} ${minutes === 1 ? 'minute' : 'minutes'} left on your hold` : ''}
    </p>
  )
}

// --- Pieces -------------------------------------------------------------------------------

function EventSummary({
  title,
  startsAt,
  timeZone,
  venue,
}: {
  title: string
  startsAt: string
  timeZone: string
  venue: string
}) {
  return (
    <div className="flex items-start gap-4">
      <DateStub utc={startsAt} timeZone={timeZone} />
      <div className="min-w-0">
        <h2 className="font-display text-[28px] leading-[1.15] font-bold text-balance">{title}</h2>
        <p className="mt-1 text-sm text-text-secondary">{formatWhen(startsAt, timeZone)}</p>
        {venue && <p className="text-sm text-muted-foreground">{venue}</p>}
      </div>
    </div>
  )
}

function Lines({ lines, problems }: { lines: Line[]; problems: Record<string, string> }) {
  return (
    <ul className="mt-6 flex flex-col gap-3 border-t border-border pt-4">
      {lines.map((line) => {
        const problem = line.tier_id ? problems[line.tier_id] : undefined
        return (
          <li key={line.tier_id ?? line.tier_name}>
            <div className="flex justify-between gap-3">
              <span className="text-text-secondary">
                {line.quantity} × {line.tier_name}
              </span>
              <span className="tabular-nums">{formatRupees(line.line_total_paise)}</span>
            </div>
            {problem && (
              <p role="alert" className="mt-1 text-sm leading-[1.45] text-danger">
                {problem}
              </p>
            )}
          </li>
        )
      })}
    </ul>
  )
}

function Totals({
  count,
  promo,
  subtotal_paise,
  discount_paise,
  total_paise,
}: {
  count: number
  promo: string | null
} & Pick<Quote, 'subtotal_paise' | 'discount_paise' | 'total_paise'>) {
  return (
    <dl className="mt-4 flex flex-col gap-2 border-t border-border pt-3">
      {discount_paise > 0 && (
        <>
          <div className="flex justify-between gap-3 text-sm">
            <dt className="text-text-secondary">Subtotal</dt>
            <dd className="tabular-nums">{formatRupees(subtotal_paise)}</dd>
          </div>
          <div className="flex justify-between gap-3 text-sm">
            <dt className="text-text-secondary">Discount{promo ? ` (${promo})` : ''}</dt>
            <dd className="text-success tabular-nums">−{formatRupees(discount_paise)}</dd>
          </div>
        </>
      )}
      <div className="flex items-baseline justify-between gap-3">
        <dt className="font-semibold">
          Total for {count} {count === 1 ? 'ticket' : 'tickets'}
        </dt>
        <dd className="text-lg leading-[1.2] font-semibold text-bulb tabular-nums">
          {formatRupees(total_paise)}
        </dd>
      </div>
    </dl>
  )
}

function BackLink({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <Link
      to={to}
      className="-ml-2 inline-flex min-h-11 press items-center gap-1 rounded-lg px-2 text-sm font-medium text-text-secondary hover:text-foreground"
    >
      <ArrowLeft aria-hidden className="size-4" />
      {children}
    </Link>
  )
}

function Loading({ label }: { label: string }) {
  return (
    <Shell>
      <p role="status" className="text-muted-foreground">
        {label}
      </p>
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
