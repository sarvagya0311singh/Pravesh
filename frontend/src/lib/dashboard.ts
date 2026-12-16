/**
 * Organiser dashboard (Milestone 9, D-059–D-062): API calls and the small pure helpers the
 * pages use. Every number arrives computed by the server; the browser only formats it.
 */
import { apiFetch } from '@/lib/api'
import type { RecentScan } from '@/lib/checkin'
import type { EventStatus } from '@/lib/events'

export type OrderStatus =
  'pending_payment' | 'paid' | 'expired' | 'cancelled' | 'refund_pending' | 'refunded'

export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  pending_payment: 'On hold',
  paid: 'Paid',
  expired: 'Hold expired',
  cancelled: 'Released',
  refund_pending: 'Refund pending',
  refunded: 'Refunded',
}

export type TicketStatus = 'valid' | 'used' | 'void'

export const TICKET_STATUS_LABEL: Record<TicketStatus, string> = {
  valid: 'Valid',
  used: 'Checked in',
  void: 'Void',
}

export interface OverviewEvent {
  id: string
  slug: string
  title: string
  status: EventStatus
  starts_at: string
  timezone: string
  sold: number
  capacity: number
  net_paise: number
  upcoming: boolean
}

export interface Overview {
  events: OverviewEvent[]
  upcoming: { events: number; sold: number; capacity: number; net_paise: number }
}

export interface DashTier {
  id: string
  name: string
  price_paise: number
  quantity: number
  sold: number
  held: number
  remaining: number
}

export interface RecentOrder {
  id: string
  ref: string
  status: OrderStatus
  buyer_name: string
  tickets: number
  tiers: string
  total_paise: number
  paid_at: string | null
  refund_reason: string | null
  refund_failed: boolean
}

export interface FailedRefund {
  order_id: string
  ref: string
  buyer_name: string
  amount_paise: number
  failed_at: string | null
  attempts: number
}

export interface Dashboard {
  event: {
    id: string
    slug: string
    title: string
    status: EventStatus
    starts_at: string
    ends_at: string
    timezone: string
    has_started: boolean
    refund_returns_seats: boolean
  }
  tiers: DashTier[]
  totals: { quantity: number; sold: number; held: number; remaining: number }
  money: { gross_paise: number; refunded_paise: number; refunding_paise: number; net_paise: number }
  orders_by_status: { status: OrderStatus; orders: number; tickets: number }[]
  sales_by_day: { date: string; tickets: number }[]
  checkin: {
    checked_in: number
    total: number
    tiers: { name: string; checked_in: number; total: number }[]
    recent: RecentScan[]
  }
  recent_orders: RecentOrder[]
  refunds: { pending: number; refunded: number; failed: FailedRefund[] }
}

export interface Attendee {
  id: string
  code: string
  tier_id: string | null
  tier_name: string
  status: TicketStatus
  void_reason: string | null
  checked_in_at: string | null
  checked_in_by: string | null
  buyer_name: string
  buyer_email: string
  order_id: string
  order_ref: string
  order_status: OrderStatus
  order_total_paise: number
  order_tickets: number
  paid_at: string | null
}

export interface AttendeePage {
  items: Attendee[]
  total: number
  page: number
  per_page: number
}

export interface AttendeeQuery {
  q?: string
  tier?: string
  status?: TicketStatus | ''
  page?: number
  perPage?: number
}

export interface RefundResult {
  order_id: string
  status: OrderStatus
  tickets_voided: number
  seats_returned: boolean
  promo_returned: boolean
}

const BASE = '/api/organiser'

export const getOverview = (signal?: AbortSignal) =>
  apiFetch<Overview>(`${BASE}/overview`, { signal })

export const getDashboard = (eventId: string, signal?: AbortSignal) =>
  apiFetch<Dashboard>(`${BASE}/events/${eventId}/dashboard`, { signal })

export function attendeesPath(eventId: string, query: AttendeeQuery): string {
  const params = new URLSearchParams()
  if (query.q?.trim()) params.set('q', query.q.trim())
  if (query.tier) params.set('tier', query.tier)
  if (query.status) params.set('status', query.status)
  params.set('page', String(query.page ?? 1))
  params.set('per_page', String(query.perPage ?? 50))
  return `${BASE}/events/${eventId}/attendees?${params.toString()}`
}

export const getAttendees = (eventId: string, query: AttendeeQuery, signal?: AbortSignal) =>
  apiFetch<AttendeePage>(attendeesPath(eventId, query), { signal })

/** Plain links: the browser downloads the streamed CSV itself (with the session cookie). */
export const exportUrl = (eventId: string, kind: 'attendees' | 'orders') =>
  `${BASE}/events/${eventId}/exports/${kind}.csv`

export const refundOrder = (eventId: string, orderId: string, reason: string) =>
  apiFetch<RefundResult>(`${BASE}/events/${eventId}/orders/${orderId}/refund`, {
    method: 'POST',
    body: { reason },
  })

export const retryRefund = (eventId: string, orderId: string) =>
  apiFetch<{ order_id: string; status: OrderStatus }>(
    `${BASE}/events/${eventId}/orders/${orderId}/refund/retry`,
    { method: 'POST' },
  )

export const REFUND_REASON_MAX = 200

/** What refunding an order will do, in plain words, for the confirmation step (D-061). */
export function refundConsequences(tickets: number, seatsReturn: boolean): string[] {
  const t = tickets === 1 ? 'Its ticket is' : `Its ${tickets} tickets are`
  return [
    `${t} voided now, so ${tickets === 1 ? 'it' : 'they'} can't be used at the door.`,
    seatsReturn
      ? `The ${tickets === 1 ? 'seat goes' : 'seats go'} back on sale.`
      : "The event has started, so the seats don't go back on sale.",
    'The buyer is emailed that you refunded the order, with your reason.',
    'The full amount goes back to how they paid. Banks usually take 5 to 7 working days.',
  ]
}

/** "₹1,99,800" style is formatRupees; this is the plain-number Indian grouping. */
export const formatCount = (n: number) => n.toLocaleString('en-IN')
