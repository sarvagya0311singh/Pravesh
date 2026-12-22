import { apiFetch } from '@/lib/api'

export type Category =
  'concert' | 'comedy' | 'theatre' | 'workshop' | 'sports' | 'festival' | 'conference' | 'other'
export type EventStatus = 'draft' | 'published' | 'cancelled'
export type PromoKind = 'percent' | 'flat'

export const CATEGORY_LABEL: Record<Category, string> = {
  concert: 'Concert',
  comedy: 'Comedy',
  theatre: 'Theatre',
  workshop: 'Workshop',
  sports: 'Sports',
  festival: 'Festival',
  conference: 'Conference',
  other: 'Other',
}

export const STATUS_LABEL: Record<EventStatus, string> = {
  draft: 'Draft',
  published: 'Published',
  cancelled: 'Cancelled',
}

export interface Tier {
  id: string
  name: string
  description: string
  price_paise: number
  quantity: number
  sale_starts_at: string | null
  sale_ends_at: string | null
  sale_starts_at_local: string | null
  sale_ends_at_local: string | null
  sort_order: number
}

export interface Promo {
  id: string
  code: string
  kind: PromoKind
  value: number
  max_uses: number | null
  valid_from: string | null
  valid_until: string | null
  valid_from_local: string | null
  valid_until_local: string | null
  is_active: boolean
}

export interface EventSummary {
  id: string
  slug: string
  title: string
  category: Category
  city: string
  timezone: string
  starts_at: string
  starts_at_local: string
  capacity: number
  status: EventStatus
  tier_count: number
  total_quantity: number
}

export interface EventDetail extends EventSummary {
  organiser_id: string
  description: string
  venue_name: string
  venue_address: string
  ends_at: string
  ends_at_local: string
  cover_url: string | null
  published_at: string | null
  cancelled_at: string | null
  created_at: string
  updated_at: string
  tiers: Tier[]
  promo_codes: Promo[]
}

export interface EventInput {
  title: string
  category: Category
  description: string
  venue_name: string
  venue_address: string
  city: string
  timezone: string
  starts_at_local: string
  ends_at_local: string
  capacity: number
}

export interface TierInput {
  name: string
  description: string
  price_paise: number
  quantity: number
  sale_starts_at_local: string | null
  sale_ends_at_local: string | null
}

export interface PromoInput {
  code: string
  kind: PromoKind
  value: number
  max_uses: number | null
}

const BASE = '/api/organiser/events'

export const listEvents = (signal?: AbortSignal) => apiFetch<EventSummary[]>(BASE, { signal })
export const getEvent = (id: string, signal?: AbortSignal) =>
  apiFetch<EventDetail>(`${BASE}/${id}`, { signal })
export const createEvent = (body: EventInput) =>
  apiFetch<EventDetail>(BASE, { method: 'POST', body })
export const updateEvent = (id: string, body: Partial<EventInput>) =>
  apiFetch<EventDetail>(`${BASE}/${id}`, { method: 'PATCH', body })
/** A change buyers are told about (Milestone 11): old and new as the email shows them. */
export interface FieldChange {
  field: string
  label: string
  old: string
  new: string
}

/** What saving would tell ticket holders; `changes` empty means no email. */
export interface ChangePreview {
  changes: FieldChange[]
  recipients: number
}

/** The confirm step's line, with the count the server gave. */
export function holdersLine(count: number): string {
  return count === 1
    ? '1 ticket holder will be emailed about this change.'
    : `${count.toLocaleString('en-IN')} ticket holders will be emailed about this change.`
}

export const previewEventChange = (id: string, body: Partial<EventInput>) =>
  apiFetch<ChangePreview>(`${BASE}/${id}/change-preview`, { method: 'POST', body })
export const deleteEvent = (id: string) => apiFetch<void>(`${BASE}/${id}`, { method: 'DELETE' })
export const publishEvent = (id: string) =>
  apiFetch<EventDetail>(`${BASE}/${id}/publish`, { method: 'POST' })
export const cancelEvent = (id: string) =>
  apiFetch<EventDetail>(`${BASE}/${id}/cancel`, { method: 'POST' })

export function uploadCover(id: string, file: File) {
  const form = new FormData()
  form.append('file', file)
  return apiFetch<EventDetail>(`${BASE}/${id}/cover`, { method: 'POST', body: form })
}
export const removeCover = (id: string) =>
  apiFetch<EventDetail>(`${BASE}/${id}/cover`, { method: 'DELETE' })

export const createTier = (id: string, body: TierInput) =>
  apiFetch<EventDetail>(`${BASE}/${id}/tiers`, { method: 'POST', body })
export const updateTier = (id: string, tierId: string, body: Partial<TierInput>) =>
  apiFetch<EventDetail>(`${BASE}/${id}/tiers/${tierId}`, { method: 'PATCH', body })
export const deleteTier = (id: string, tierId: string) =>
  apiFetch<EventDetail>(`${BASE}/${id}/tiers/${tierId}`, { method: 'DELETE' })
export const reorderTiers = (id: string, tierIds: string[]) =>
  apiFetch<EventDetail>(`${BASE}/${id}/tiers/order`, { method: 'PUT', body: { tier_ids: tierIds } })

export const createPromo = (id: string, body: PromoInput) =>
  apiFetch<EventDetail>(`${BASE}/${id}/promo-codes`, { method: 'POST', body })
export const setPromoActive = (id: string, promoId: string, active: boolean) =>
  active
    ? apiFetch<EventDetail>(`${BASE}/${id}/promo-codes/${promoId}`, {
        method: 'PATCH',
        body: { is_active: true },
      })
    : apiFetch<EventDetail>(`${BASE}/${id}/promo-codes/${promoId}/deactivate`, {
        method: 'POST',
      })

/**
 * Live capacity check for the tier editor (the API enforces the same rule, D-026).
 * Returns how many tickets are still free for the tier being edited and an error message
 * when `quantity` doesn't fit.
 */
export function checkTierCapacity(
  capacity: number,
  tiers: Pick<Tier, 'id' | 'quantity'>[],
  quantity: number,
  editingTierId?: string,
): { remaining: number; error?: string } {
  const others = tiers.filter((t) => t.id !== editingTierId).reduce((sum, t) => sum + t.quantity, 0)
  const remaining = Math.max(capacity - others, 0)
  if (quantity > remaining) {
    return {
      remaining,
      error:
        remaining === 0
          ? `All ${capacity.toLocaleString('en-IN')} places are already given to other tiers. Lower another tier or raise the capacity.`
          : `Only ${remaining.toLocaleString('en-IN')} tickets left within the capacity of ${capacity.toLocaleString('en-IN')}.`,
    }
  }
  return { remaining }
}

export function describePromo(promo: Pick<Promo, 'kind' | 'value'>, format: (p: number) => string) {
  return promo.kind === 'percent' ? `${promo.value}% off` : `${format(promo.value)} off`
}
