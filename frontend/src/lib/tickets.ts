import { apiFetch } from '@/lib/api'

export type TicketStatus = 'valid' | 'used' | 'void'

export interface TicketEvent {
  slug: string
  title: string
  status: string
  starts_at: string
  ends_at: string
  starts_at_local: string
  timezone: string
  venue_name: string
  venue_address: string
  city: string
  is_past: boolean
}

export interface TicketSummary {
  id: string
  /** XXXX-XXXX, for typing at the door if the QR won't scan. */
  code: string
  tier_name: string
  status: TicketStatus
  void_reason: string | null
}

export interface EventTickets {
  event: TicketEvent
  tickets: TicketSummary[]
}

export interface Ticket extends TicketSummary {
  order_id: string
  issued_at: string
  checked_in_at: string | null
  voided_at: string | null
  /** The signed QR text (D-049); null for a void ticket. */
  qr: string | null
  event: TicketEvent
}

/** The buyer's tickets grouped by event, upcoming first (GET /api/me/tickets). */
export const fetchMyTickets = (signal?: AbortSignal) =>
  apiFetch<{ events: EventTickets[] }>('/api/me/tickets', { signal }).then((r) => r.events)

export const fetchTicket = (id: string, signal?: AbortSignal) =>
  apiFetch<Ticket>(`/api/me/tickets/${encodeURIComponent(id)}`, { signal })

/** "Email my tickets again" (Milestone 11): the order's valid tickets, at most 3 times an hour. */
export const emailTicketsAgain = (orderId: string) =>
  apiFetch<{ message: string }>(`/api/me/orders/${encodeURIComponent(orderId)}/email-tickets`, {
    method: 'POST',
  })

/** "Add to calendar": an .ics download for a valid ticket to an upcoming event. */
export const calendarUrl = (ticketId: string) =>
  `/api/me/tickets/${encodeURIComponent(ticketId)}/calendar.ics`

export const STATUS_LABEL: Record<TicketStatus, string> = {
  valid: 'Valid',
  used: 'Checked in',
  void: 'Not valid',
}

/** Why a ticket is void, in plain words. */
export function voidReasonLabel(reason: string | null): string {
  switch (reason) {
    case 'refunded':
      return 'This order was refunded.'
    case 'organiser_refund':
      return 'The organiser refunded this order.'
    case 'event_cancelled':
      return 'The event was cancelled.'
    default:
      return 'This ticket can’t be used.'
  }
}
