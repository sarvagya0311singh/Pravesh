/** Minimal admin (Milestone 9, D-063): users, all events, and what needs attention. */
import { apiFetch } from '@/lib/api'
import type { Role } from '@/lib/auth'
import type { EventStatus } from '@/lib/events'

export interface AdminUser {
  id: string
  name: string
  email: string
  role: Role
  is_active: boolean
  created_at: string
}

export interface AdminEvent {
  id: string
  slug: string
  title: string
  status: EventStatus
  starts_at: string
  timezone: string
  city: string
  organiser_name: string
}

export interface Attention {
  payment_reviews: {
    payment_id: string
    razorpay_payment_id: string
    order_id: string
    order_ref: string
    event_id: string
    event_title: string
    amount_paise: number
    currency: string
    review_note: string
    created_at: string
  }[]
  failed_refunds: {
    payment_id: string
    order_id: string
    order_ref: string
    event_id: string
    event_title: string
    buyer_name: string
    amount_paise: number
    failed_at: string | null
    attempts: number
  }[]
  failed_emails: {
    id: string
    kind: string
    attempts: number
    last_error: string | null
    created_at: string
  }[]
}

export const searchUsers = (q: string, signal?: AbortSignal) =>
  apiFetch<{ items: AdminUser[] }>(`/api/admin/users?q=${encodeURIComponent(q)}`, { signal })

export const setSuspended = (userId: string, suspended: boolean) =>
  apiFetch<AdminUser>(`/api/admin/users/${userId}/${suspended ? 'suspend' : 'reactivate'}`, {
    method: 'POST',
  })

export const listAllEvents = (signal?: AbortSignal) =>
  apiFetch<{ items: AdminEvent[] }>('/api/admin/events', { signal })

export const getAttention = (signal?: AbortSignal) =>
  apiFetch<Attention>('/api/admin/attention', { signal })

export const EMAIL_KIND_LABEL: Record<string, string> = {
  ticket_confirmation: 'Ticket confirmation',
  refund_notice: 'Refund notice',
  verify_email: 'Verify email',
  password_reset: 'Password reset',
  staff_invite: 'Staff invite',
}
