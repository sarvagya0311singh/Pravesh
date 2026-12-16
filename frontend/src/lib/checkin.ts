/**
 * Check-in (Milestone 8, D-054–D-056): the scanner's API calls, check-in staff management,
 * and the small pure helpers the scanner relies on (code formatting, the repeat-scan gate).
 */
import { apiFetch } from '@/lib/api'

export type ScanRole = 'organiser' | 'admin' | 'staff'

export interface ScanEvent {
  id: string
  title: string
  status: 'draft' | 'published' | 'cancelled'
  starts_at: string
  ends_at: string
  timezone: string
  venue_name: string
  city: string
  role: ScanRole
  can_undo: boolean
  opens_at: string
  closes_at: string
  is_open: boolean
}

export type ScanResult = 'valid' | 'already_used' | 'void' | 'wrong_event' | 'invalid'

export interface ScanResponse {
  result: ScanResult
  ticket: { id: string; code: string; tier_name: string } | null
  first_name: string | null
  checked_in_at: string | null
  checked_in_by: string | null
  void_reason: string | null
}

export interface RecentScan {
  at: string
  result: ScanResult | 'undone'
  code: string | null
  tier_name: string | null
  by: string | null
}

export interface CheckinStats {
  checked_in: number
  total: number
  tiers: { name: string; checked_in: number; total: number }[]
  recent: RecentScan[]
}

export type ScanInput = { token: string } | { code: string }

const id = encodeURIComponent

export const fetchScanEvents = (signal?: AbortSignal) =>
  apiFetch<ScanEvent[]>('/api/checkin/events', { signal })

export const fetchScanEvent = (eventId: string, signal?: AbortSignal) =>
  apiFetch<ScanEvent>(`/api/checkin/${id(eventId)}`, { signal })

export const scanTicket = (eventId: string, input: ScanInput) =>
  apiFetch<ScanResponse>(`/api/checkin/${id(eventId)}/scan`, { method: 'POST', body: input })

export const undoCheckin = (eventId: string, ticketId: string) =>
  apiFetch<{ ticket_id: string; status: 'valid' }>(
    `/api/checkin/${id(eventId)}/tickets/${id(ticketId)}/undo`,
    { method: 'POST' },
  )

export const fetchCheckinStats = (eventId: string, signal?: AbortSignal) =>
  apiFetch<CheckinStats>(`/api/checkin/${id(eventId)}/stats`, { signal })

// --- Check-in staff (the organiser's event editor) --------------------------------------

export interface StaffMember {
  user_id: string
  name: string
  email: string
  added_at: string
}

export interface StaffInvite {
  id: string
  email: string
  created_at: string
  expires_at: string
  expired: boolean
}

export interface StaffList {
  staff: StaffMember[]
  invites: StaffInvite[]
}

const staffPath = (eventId: string) => `/api/organiser/events/${id(eventId)}/staff`

export const fetchStaff = (eventId: string, signal?: AbortSignal) =>
  apiFetch<StaffList>(staffPath(eventId), { signal })

export const inviteStaff = (eventId: string, email: string) =>
  apiFetch<StaffInvite>(`${staffPath(eventId)}/invites`, { method: 'POST', body: { email } })

export const cancelStaffInvite = (eventId: string, inviteId: string) =>
  apiFetch<void>(`${staffPath(eventId)}/invites/${id(inviteId)}`, { method: 'DELETE' })

export const removeStaff = (eventId: string, userId: string) =>
  apiFetch<void>(`${staffPath(eventId)}/${id(userId)}`, { method: 'DELETE' })

export const acceptStaffInvite = (token: string) =>
  apiFetch<{ event_id: string; event_title: string }>('/api/staff/accept', {
    method: 'POST',
    body: { token },
  })

// --- Pure helpers -----------------------------------------------------------------------

const CROCKFORD = /[0-9A-HJKMNP-TV-Z]/

/**
 * What the door person types -> "XXXX-XXXX" as they type: upper case, Crockford look-alikes
 * mapped (O -> 0, I and L -> 1), anything else dropped, the dash added after four characters.
 */
export function formatTicketCode(typed: string): string {
  const chars = [...typed.toUpperCase()]
    .map((c) => (c === 'O' ? '0' : c === 'I' || c === 'L' ? '1' : c))
    .filter((c) => CROCKFORD.test(c))
    .slice(0, 8)
    .join('')
  return chars.length > 4 ? `${chars.slice(0, 4)}-${chars.slice(4)}` : chars
}

export const isCompleteCode = (formatted: string) => /^[0-9A-Z]{4}-[0-9A-Z]{4}$/.test(formatted)

/** How long the same QR is ignored after a result, so one ticket isn't scanned twice. */
export const REPEAT_COOLDOWN_MS = 3000

/**
 * Decides whether a QR the camera just read should be sent. The camera reads the same code
 * many times a second, so the same text is ignored for 3 seconds after its result was shown
 * (and after that result was dismissed). A different ticket goes straight through.
 */
export class ScanGate {
  private last: { text: string; at: number } | null = null
  private readonly cooldownMs: number

  constructor(cooldownMs = REPEAT_COOLDOWN_MS) {
    this.cooldownMs = cooldownMs
  }

  accepts(text: string, now: number): boolean {
    return !(this.last && this.last.text === text && now - this.last.at < this.cooldownMs)
  }

  /** Call when a result for `text` is shown, and again when it is dismissed. */
  mark(text: string, now: number): void {
    this.last = { text, at: now }
  }
}

/** The big words for a red result. */
export function reasonFor(scan: ScanResponse): string {
  switch (scan.result) {
    case 'void':
      return scan.void_reason === 'refunded' || scan.void_reason === 'organiser_refund'
        ? 'Refunded'
        : scan.void_reason === 'event_cancelled'
          ? 'Event cancelled'
          : 'Ticket cancelled'
    case 'wrong_event':
      return 'Different event'
    case 'invalid':
      return 'Not a Pravesh ticket, or the code is wrong'
    default:
      return ''
  }
}

export const RECENT_LABEL: Record<RecentScan['result'], string> = {
  valid: 'Checked in',
  already_used: 'Already used',
  void: 'Not valid',
  wrong_event: 'Different event',
  invalid: 'Not a ticket',
  undone: 'Check-in undone',
}
