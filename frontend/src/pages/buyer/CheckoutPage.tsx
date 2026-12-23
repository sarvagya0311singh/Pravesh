import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Clock,
  Info,
  LoaderCircle,
  RotateCcw,
  Ticket,
  TimerOff,
} from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { DateStub } from '@/components/buyer/DateStub'
import { Notice } from '@/components/buyer/Notice'
import { SiteHeader } from '@/components/buyer/SiteHeader'
import { DemoEmailNote, DemoPaymentHint } from '@/components/demo/DemoNotices'
import { EmailTicketsButton } from '@/components/tickets/EmailTicketsButton'
import { LoadError } from '@/components/feedback/LoadError'
import { Button, buttonVariants } from '@/components/ui/button'
import { usePublicEvent } from '@/hooks/useCatalogue'
import { useCountdown } from '@/hooks/useCountdown'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { ApiError } from '@/lib/api'
import {
  cancelOrder,
  clearHoldKey,
  CONFIRM_POLL_MS,
  CONFIRM_TIMEOUT_MS,
  clockOffset,
  createHold,
  formatCountdown,
  getOrder,
  getQuote,
  holdKeyFor,
  isPaymentsNotSetUp,
  msLeft,
  requestedItems,
  spokenCountdown,
  startPayment,
  URGENT_MS,
  verifyPayment,
  type CheckoutBody,
  type Line,
  type Order,
  type Quote,
} from '@/lib/checkout'
import { formatWhen } from '@/lib/datetime'
import { errorMessage } from '@/lib/errors'
import { formatRupees } from '@/lib/money'
import { openCheckout } from '@/lib/razorpay'
import { cn } from '@/lib/utils'

/**
 * /checkout (D-036).
 * - ?event=<slug>&t=<tier>:<n>: the selection. Prices come from the server (quote), a promo
 *   code can be applied, and "Reserve tickets" creates the hold.
 * - ?order=<id>: a hold. Shows the countdown (server time), the locked totals, Pay (Razorpay
 *   Checkout, D-043) and Cancel; when time runs out, the seats are released and the buyer
 *   can try again. Once the server says paid, it shows the confirmation.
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

  const missingEvent = query.error instanceof ApiError && query.error.status === 404
  if (!slug || (!event && missingEvent)) {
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
  // Data already on screen wins: a failed background refresh never replaces it.
  if (!event && query.isError) {
    return (
      <Shell>
        <LoadError
          titleAs="h1"
          title="We couldn't load your selection"
          error={query.error}
          onRetry={() => query.refetch()}
          back={
            <Link to="/" className={buttonVariants({ variant: 'ghost' })}>
              See what's on
            </Link>
          }
        />
      </Shell>
    )
  }
  if (!event) return <Loading label="Loading your selection…" />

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

type PayPhase = 'idle' | 'opening' | 'checkout' | 'confirming' | 'slow'
type PayProblem =
  { kind: 'not_set_up' } | { kind: 'dismissed' } | { kind: 'failed' | 'error'; message: string }

function OrderView({ id }: { id: string }) {
  const queryClient = useQueryClient()
  const [phase, setPhase] = useState<PayPhase>('idle')
  const [problem, setProblem] = useState<PayProblem | null>(null)
  const [paymentStarted, setPaymentStarted] = useState(false)

  const query = useQuery({
    queryKey: ['order', id],
    queryFn: async ({ signal }) => withOffset(await getOrder(id, signal)),
    retry: false,
    refetchInterval: (q) => {
      const held = q.state.data
      // After Checkout says "paid", ask every 2 seconds until the server agrees (it
      // confirms only from Razorpay's own word: the verify call, the webhook or the cron).
      if (phase === 'confirming' && held?.order.status !== 'paid') return CONFIRM_POLL_MS
      // Once the timer reads 0, keep asking until the server has released the seats (its
      // clock may be a moment behind ours, and it releases on read).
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
  const status = order?.status
  useEffect(() => {
    if (status && status !== 'pending_payment' && slug)
      void queryClient.invalidateQueries({ queryKey: ['public-event', slug] })
    if (status === 'paid' || status === 'refund_pending' || status === 'refunded')
      void queryClient.invalidateQueries({ queryKey: ['my-orders'] })
  }, [status, slug, queryClient])

  // Stop the fast polling after a minute; the webhook and the cron still finish the job.
  useEffect(() => {
    if (phase !== 'confirming') return
    const timer = setTimeout(() => setPhase('slow'), CONFIRM_TIMEOUT_MS)
    return () => clearTimeout(timer)
  }, [phase])

  const cancel = useMutation({
    mutationFn: () => cancelOrder(id),
    onSuccess: (o) => {
      queryClient.setQueryData(['order', id], withOffset(o))
      void queryClient.invalidateQueries({ queryKey: ['my-orders'] })
      if (o.event) void queryClient.invalidateQueries({ queryKey: ['public-event', o.event.slug] })
    },
  })

  async function pay() {
    setProblem(null)
    setPhase('opening')
    try {
      const options = await startPayment(id)
      setPaymentStarted(true)
      await openCheckout(options, {
        onSuccess: (response) => {
          setProblem(null)
          setPhase('confirming')
          // The server checks the signature and asks Razorpay; if this call fails, the
          // webhook or the reconcile cron still confirms the payment, so polling goes on.
          verifyPayment(response)
            .then(() => refetch())
            .catch(() => undefined)
        },
        onDismiss: () => {
          setPhase((p) => (p === 'checkout' || p === 'opening' ? 'idle' : p))
          setProblem((p) => p ?? { kind: 'dismissed' })
        },
        onFailure: (response) =>
          setProblem({
            kind: 'failed',
            message: response.error?.description ?? 'The payment didn’t go through.',
          }),
      })
      setPhase((p) => (p === 'opening' ? 'checkout' : p))
    } catch (err) {
      setPhase('idle')
      if (isPaymentsNotSetUp(err)) {
        setProblem({ kind: 'not_set_up' })
      } else {
        setProblem({
          kind: 'error',
          message:
            err instanceof ApiError
              ? err.message
              : 'We couldn’t open the payment window. Check your connection and try again.',
        })
        if (err instanceof ApiError && err.status === 409) void refetch()
      }
    }
  }

  function checkAgain() {
    setPhase('confirming')
    void refetch()
  }

  // Data already on screen wins: while payment is being confirmed the order is asked for
  // every 2 seconds, and one failed answer must not replace the page (polling carries on).
  if (!order && query.isPending) return <Loading label="Loading your order…" />
  if (!order) {
    const missing = query.error instanceof ApiError && query.error.status === 404
    if (missing) {
      return (
        <Shell>
          <h1 className="text-[28px] leading-[1.2] font-semibold">Order not found</h1>
          <p className="mt-2 text-text-secondary">
            This order doesn’t exist or belongs to another account.
          </p>
          <Link to="/" className={buttonVariants({ size: 'lg', className: 'mt-6' })}>
            See what's on
          </Link>
        </Shell>
      )
    }
    return (
      <Shell>
        <LoadError
          titleAs="h1"
          title="We couldn't load your order"
          error={query.error}
          onRetry={() => query.refetch()}
          back={
            <Link to="/" className={buttonVariants({ variant: 'ghost' })}>
              See what's on
            </Link>
          }
        />
      </Shell>
    )
  }

  if (order.status === 'paid') return <Confirmed order={order} />

  const confirming = phase === 'confirming' || phase === 'slow'
  const expired = order.status === 'expired' || timeUp
  const ev = order.event
  const retryParams = new URLSearchParams([
    ...(ev ? [['event', ev.slug]] : []),
    ...order.items.filter((i) => i.tier_id).map((i) => ['t', `${i.tier_id}:${i.quantity}`]),
  ])
  const tryAgain = `/checkout?${retryParams.toString()}`
  const urgent = left <= URGENT_MS
  const tooLate = left < MIN_MS_TO_PAY
  const holding = pending && !timeUp

  return (
    <Shell>
      {ev && <BackLink to={`/e/${ev.slug}`}>Back to event</BackLink>}
      <h1 className="mt-2 text-[28px] leading-[1.2] font-semibold">
        {holding ? 'Your seats are held' : 'Your order'}
      </h1>

      {holding && (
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
      {holding && <MinuteAnnouncer ms={left} />}

      {expired && (paymentStarted || confirming) && (
        <div className="mt-6">
          <Notice
            tone="urgent"
            icon={<TimerOff className="size-5" />}
            title="Your hold ended during payment"
          >
            If money was taken, we’ll confirm your tickets if the seats are still free, or refund
            you in full automatically. Your orders on your account will show which.
          </Notice>
          <div className="mt-4 flex flex-col gap-2">
            <Link to="/account" className={buttonVariants({ size: 'lg', className: 'w-full' })}>
              See your orders
            </Link>
            <Link
              to={tryAgain}
              className={buttonVariants({ size: 'lg', variant: 'ghost', className: 'w-full' })}
            >
              Start a new checkout
            </Link>
          </div>
        </div>
      )}

      {expired && !paymentStarted && !confirming && (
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

      {order.status === 'refund_pending' && (
        <div className="mt-6">
          <Notice
            tone="neutral"
            icon={<RotateCcw className="size-5" />}
            title="Your payment is being refunded"
          >
            Your payment arrived after the hold ended and the seats had gone, so we’re refunding{' '}
            {formatRupees(order.total_paise)} in full. Refunds usually reach you within 5 to 7
            working days.
          </Notice>
        </div>
      )}

      {order.status === 'refunded' && (
        <div className="mt-6">
          <Notice tone="neutral" icon={<RotateCcw className="size-5" />} title="Refunded">
            {formatRupees(order.total_paise)} went back to the way you paid. It usually reaches you
            within 5 to 7 working days.
          </Notice>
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

      {holding && (
        <div className="mt-6 flex flex-col gap-3">
          {confirming ? (
            <ConfirmingNotice slow={phase === 'slow'} onCheckAgain={checkAgain} />
          ) : (
            <>
              <Button
                size="lg"
                className="h-14 rounded-xl text-base"
                disabled={phase !== 'idle' || tooLate}
                onClick={() => void pay()}
              >
                {phase === 'opening' ? (
                  <>
                    <LoaderCircle aria-hidden className="size-5 animate-spin" />
                    Opening payment…
                  </>
                ) : phase === 'checkout' ? (
                  'Finish paying in the Razorpay window'
                ) : (
                  `Pay ${formatRupees(order.total_paise)}`
                )}
              </Button>
              <DemoPaymentHint />
              {tooLate && (
                <p className="text-center text-sm text-muted-foreground">
                  Less than 30 seconds left, which isn’t enough time to pay.
                </p>
              )}
              <PayProblemNotice problem={problem} />
              <Button
                variant="ghost"
                size="lg"
                disabled={cancel.isPending || phase !== 'idle'}
                onClick={() => cancel.mutate()}
              >
                {cancel.isPending ? 'Releasing seats…' : 'Cancel and release seats'}
              </Button>
              {cancel.isError && (
                <p role="alert" className="text-center text-sm text-danger">
                  {errorMessage(cancel.error)}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </Shell>
  )
}

/** A hold with less time left than this can't start a payment (D-043). */
const MIN_MS_TO_PAY = 30_000

function PayProblemNotice({ problem }: { problem: PayProblem | null }) {
  if (!problem) return null
  if (problem.kind === 'not_set_up')
    return (
      <Notice tone="neutral" icon={<Info className="size-5" />} title="Payments aren’t set up yet">
        This Pravesh server has no Razorpay test keys yet, so it can’t take payments. Nothing has
        been charged, and your seats stay held until the timer runs out.
      </Notice>
    )
  if (problem.kind === 'dismissed')
    return (
      <Notice tone="neutral" icon={<Info className="size-5" />} title="Payment window closed">
        Nothing was charged. Your seats stay held until the timer runs out, so you can pay again.
      </Notice>
    )
  return (
    <Notice
      tone="danger"
      icon={<AlertTriangle className="size-5" />}
      title={problem.kind === 'failed' ? 'The payment didn’t go through' : 'Payment couldn’t start'}
    >
      {problem.message} Your seats stay held until the timer runs out, so you can try again.
    </Notice>
  )
}

function ConfirmingNotice({ slow, onCheckAgain }: { slow: boolean; onCheckAgain: () => void }) {
  if (!slow)
    return (
      <Notice
        tone="neutral"
        icon={<LoaderCircle className="size-5 animate-spin" />}
        title="Confirming your payment…"
      >
        This usually takes a few seconds. Please keep this page open.
      </Notice>
    )
  return (
    <>
      <Notice
        tone="neutral"
        icon={<Clock className="size-5" />}
        title="Still confirming your payment"
      >
        Razorpay hasn’t confirmed it yet. You won’t be charged twice: if money was taken, your order
        is confirmed or refunded automatically, and Your orders will show it.
      </Notice>
      <Button variant="secondary" size="lg" onClick={onCheckAgain}>
        Check again
      </Button>
    </>
  )
}

/** The order is paid: the one celebratory moment in the app (DESIGN.md, Motion). */
function Confirmed({ order }: { order: Order }) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    heading.current?.focus()
  }, [])
  const ev = order.event
  const count = order.ticket_count
  return (
    <Shell>
      <div className="animate-confirm-in">
        <div className="flex flex-col items-center pt-4 text-center">
          <span
            aria-hidden
            className="grid size-16 animate-confirm-check place-items-center rounded-full bg-success/12 text-success"
          >
            <Check className="size-8" strokeWidth={2.5} />
          </span>
          <h1
            ref={heading}
            tabIndex={-1}
            className="mt-4 text-[32px] leading-[1.15] font-semibold outline-none"
          >
            You’re in!
          </h1>
          <p className="mt-2 text-text-secondary">
            Payment received. Your {count === 1 ? 'ticket is' : `${count} tickets are`} confirmed.
          </p>
        </div>

        <section className="mt-8 rounded-lg border border-border bg-card p-5">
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
            count={count}
            promo={order.promo_code}
            subtotal_paise={order.subtotal_paise}
            discount_paise={order.discount_paise}
            total_paise={order.total_paise}
            paid
          />
        </section>

        <p className="mt-6 text-center text-sm text-muted-foreground">
          Your QR {count === 1 ? 'ticket is' : 'tickets are'} ready, and we’ve emailed{' '}
          {count === 1 ? 'it' : 'them'} to you too.
          <DemoEmailNote />
        </p>

        <div className="mt-4 flex flex-col gap-2">
          <Link to="/tickets" className={buttonVariants({ size: 'lg', className: 'w-full' })}>
            View your {count === 1 ? 'ticket' : 'tickets'}
          </Link>
          <Link
            to="/account"
            className={buttonVariants({ size: 'lg', variant: 'secondary', className: 'w-full' })}
          >
            See your orders
          </Link>
          <EmailTicketsButton orderId={order.id} />
          {ev && (
            <Link
              to={`/e/${ev.slug}`}
              className={buttonVariants({ size: 'lg', variant: 'ghost', className: 'w-full' })}
            >
              Back to event
            </Link>
          )}
        </div>
      </div>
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
  paid = false,
}: {
  count: number
  promo: string | null
  paid?: boolean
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
          {paid ? 'Paid' : 'Total'} for {count} {count === 1 ? 'ticket' : 'tickets'}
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
