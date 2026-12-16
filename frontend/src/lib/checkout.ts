/**
 * Checkout and orders API (D-036, D-037): quotes, seat holds, orders. Prices always come from
 * the server; the browser only says which tiers and how many.
 */
import { ApiError, apiFetch } from '@/lib/api'
import type { PublicTier } from '@/lib/catalogue'

export type OrderStatus =
  'pending_payment' | 'paid' | 'expired' | 'cancelled' | 'refund_pending' | 'refunded'

export interface CheckoutItem {
  tier_id: string
  quantity: number
}

export interface CheckoutBody {
  event_slug: string
  items: CheckoutItem[]
  promo_code?: string | null
}

export interface Line {
  tier_id: string | null
  tier_name: string
  quantity: number
  unit_price_paise: number
  line_total_paise: number
}

export interface Quote {
  items: Line[]
  ticket_count: number
  subtotal_paise: number
  discount_paise: number
  total_paise: number
  promo_code: string | null
  currency: string
}

export interface Order extends Quote {
  id: string
  status: OrderStatus
  hold_expires_at: string
  /** The server's clock when the order was sent: the countdown corrects for a wrong phone clock. */
  server_now: string
  created_at: string
  paid_at: string | null
  cancelled_at: string | null
  event: {
    slug: string
    title: string
    starts_at: string
    timezone: string
    venue_name: string
    city: string
  } | null
}

export function getQuote(body: CheckoutBody): Promise<Quote> {
  return apiFetch('/api/checkout/quote', { method: 'POST', body })
}

export function createHold(body: CheckoutBody, idempotencyKey: string): Promise<Order> {
  return apiFetch('/api/checkout/holds', {
    method: 'POST',
    body,
    headers: { 'Idempotency-Key': idempotencyKey },
  })
}

export function getOrder(id: string, signal?: AbortSignal): Promise<Order> {
  return apiFetch(`/api/orders/${encodeURIComponent(id)}`, { signal })
}

export function cancelOrder(id: string): Promise<Order> {
  return apiFetch(`/api/orders/${encodeURIComponent(id)}/cancel`, { method: 'POST' })
}

export function listMyOrders(signal?: AbortSignal): Promise<Order[]> {
  return apiFetch('/api/me/orders', { signal })
}

// --- Payment (D-041, D-043) ----------------------------------------------------------------

/** What Razorpay Checkout needs, from POST /api/orders/{id}/pay. */
export interface PayOptions {
  order_id: string
  key_id: string
  razorpay_order_id: string
  amount: number
  currency: string
  name: string
  description: string
  prefill: { name: string; email: string }
  /** Seconds left on the hold. */
  timeout: number
}

export interface VerifyResult {
  order_id: string
  /** "paid", "processing" (not captured yet), or the order's status. */
  status: string
}

export function startPayment(orderId: string): Promise<PayOptions> {
  return apiFetch(`/api/orders/${encodeURIComponent(orderId)}/pay`, { method: 'POST' })
}

export function verifyPayment(body: {
  razorpay_order_id: string
  razorpay_payment_id: string
  razorpay_signature: string
}): Promise<VerifyResult> {
  return apiFetch('/api/payments/verify', { method: 'POST', body })
}

/** The server has no Razorpay keys (D-045). */
export function isPaymentsNotSetUp(err: unknown): boolean {
  return err instanceof ApiError && err.body.code === 'payments_not_configured'
}

/** How long to keep asking for "paid" after Checkout reports success. */
export const CONFIRM_POLL_MS = 2_000
export const CONFIRM_TIMEOUT_MS = 60_000

// --- The selection a checkout link asks for ------------------------------------------------

/**
 * t=<id>:<n> params as checkout items, in tier order. Unlike the event page's selection it
 * does not drop tiers that sold out meanwhile: the server answers with the exact reason
 * ("Only 1 left for General."), which is more useful than a line silently disappearing.
 */
export function requestedItems(params: URLSearchParams, tiers: PublicTier[]): CheckoutItem[] {
  const wanted = new Map<string, number>()
  for (const raw of params.getAll('t')) {
    const [id, count] = raw.split(':')
    const n = Number(count)
    if (!tiers.some((t) => t.id === id) || !Number.isInteger(n) || n < 1) continue
    wanted.set(id, Math.min((wanted.get(id) ?? 0) + n, 99))
  }
  return tiers
    .filter((t) => wanted.has(t.id))
    .map((t) => ({ tier_id: t.id, quantity: wanted.get(t.id)! }))
}

// --- Idempotency key ----------------------------------------------------------------------

const KEY_PREFIX = 'pravesh:hold-key:'

function storageKey(body: CheckoutBody): string {
  const items = body.items.map((i) => `${i.tier_id}:${i.quantity}`).join(',')
  return `${KEY_PREFIX}${body.event_slug}|${items}|${body.promo_code ?? ''}`
}

function newKey(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
}

/**
 * The Idempotency-Key for reserving this exact selection. It is kept (in this tab) until a
 * hold succeeds, so a retry after a dropped connection sends the same key and gets the same
 * order back instead of a second hold.
 */
export function holdKeyFor(body: CheckoutBody): string {
  const k = storageKey(body)
  try {
    const existing = sessionStorage.getItem(k)
    if (existing) return existing
    const key = newKey()
    sessionStorage.setItem(k, key)
    return key
  } catch {
    return newKey() // storage blocked: still safe, just no retry protection across reloads
  }
}

/** Forget the key once its hold exists, so a later checkout of the same seats is new. */
export function clearHoldKey(body: CheckoutBody): void {
  try {
    sessionStorage.removeItem(storageKey(body))
  } catch {
    // ignore
  }
}

// --- Countdown ----------------------------------------------------------------------------

/** The last stretch of a hold, shown in Urgency Orange (DESIGN.md). */
export const URGENT_MS = 2 * 60_000

/** Milliseconds between the server's clock and this device's (add it to Date.now()). */
export function clockOffset(serverNow: string, receivedAt: number = Date.now()): number {
  const server = Date.parse(serverNow)
  return Number.isNaN(server) ? 0 : server - receivedAt
}

/** Time left on a hold, never negative. */
export function msLeft(expiresAt: string, offset: number, now: number = Date.now()): number {
  return Math.max(0, Date.parse(expiresAt) - (now + offset))
}

/** 599_400 -> "10:00", 61_000 -> "01:01", 0 -> "00:00". Rounds up, so "00:00" means over. */
export function formatCountdown(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000))
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
}

/** "9 minutes 5 seconds": for screen readers, which shouldn't hear every tick. */
export function spokenCountdown(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000))
  const m = Math.floor(total / 60)
  const s = total % 60
  const parts = []
  if (m) parts.push(`${m} ${m === 1 ? 'minute' : 'minutes'}`)
  if (s || !m) parts.push(`${s} ${s === 1 ? 'second' : 'seconds'}`)
  return parts.join(' ')
}

export const STATUS_LABEL: Record<OrderStatus, string> = {
  pending_payment: 'On hold',
  paid: 'Paid',
  expired: 'Hold expired',
  cancelled: 'Cancelled',
  refund_pending: 'Refund on its way',
  refunded: 'Refunded',
}
