/**
 * Public catalogue API (D-031): GET /api/events, /api/events/filters, /api/events/{slug}.
 * No login needed; an organiser's own draft comes back as a preview.
 */
import { apiFetch } from '@/lib/api'
import type { Category, EventStatus } from '@/lib/events'

/**
 * Sale states the API sends (sold_out arrived with inventory, D-035). Anything unknown is
 * treated as "not available" rather than breaking.
 */
export type SaleState = 'on_sale' | 'not_started' | 'ended' | 'sold_out' | (string & {})

export interface PublicTier {
  id: string
  name: string
  description: string
  price_paise: number
  sale_state: SaleState
  sale_starts_at: string | null
  sale_starts_at_local: string | null
  sale_ends_at: string | null
  sale_ends_at_local: string | null
  /** Seats not held or sold (D-035); absent means "not limited here". */
  remaining?: number | null
  /** The server's "Only N left" rule: 10 or fewer, or 10% or less of the tier. */
  low_stock?: boolean
}

export interface PublicEventCard {
  slug: string
  title: string
  category: Category
  venue_name: string
  city: string
  timezone: string
  starts_at: string
  starts_at_local: string
  ends_at: string
  cover_url: string | null
  price_from_paise: number | null
  sale_opens_at: string | null
}

export interface PublicEventPage {
  items: PublicEventCard[]
  next_cursor: string | null
}

export interface PublicFilters {
  cities: string[]
  categories: Category[]
}

export interface PublicEvent {
  slug: string
  title: string
  category: Category
  description: string
  venue_name: string
  venue_address: string
  city: string
  timezone: string
  starts_at: string
  starts_at_local: string
  ends_at: string
  ends_at_local: string
  status: EventStatus
  has_ended: boolean
  is_preview: boolean
  cover_url: string | null
  price_from_paise: number | null
  tiers: PublicTier[]
}

export interface CatalogueQuery {
  city?: string
  category?: Category
  from?: string
  to?: string
  q?: string
}

export function listPublicEvents(
  query: CatalogueQuery,
  cursor: string | null,
  signal?: AbortSignal,
): Promise<PublicEventPage> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value) params.set(key, value)
  }
  if (cursor) params.set('cursor', cursor)
  const qs = params.toString()
  return apiFetch(`/api/events${qs ? `?${qs}` : ''}`, { signal })
}

export const getPublicFilters = (signal?: AbortSignal) =>
  apiFetch<PublicFilters>('/api/events/filters', { signal })

export const getPublicEvent = (slug: string, signal?: AbortSignal) =>
  apiFetch<PublicEvent>(`/api/events/${encodeURIComponent(slug)}`, { signal })

/** A Google Maps search for the venue (D-031). */
export function mapsUrl(event: Pick<PublicEvent, 'venue_name' | 'venue_address' | 'city'>) {
  const query = [event.venue_name, event.venue_address, event.city].filter(Boolean).join(', ')
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`
}
