/**
 * Ticket selection on the event page (client-side until checkout, D-031).
 * At most 4 tickets per order across all tiers (D-016).
 */
import type { PublicTier } from '@/lib/catalogue'
import { formatRupees } from '@/lib/money'

export const MAX_PER_ORDER = 4

/** tier id -> quantity (only tiers with a quantity above 0). */
export type Selection = Record<string, number>

export function totalTickets(selection: Selection): number {
  return Object.values(selection).reduce((sum, n) => sum + n, 0)
}

export function totalPaise(selection: Selection, tiers: PublicTier[]): number {
  return tiers.reduce((sum, t) => sum + (selection[t.id] ?? 0) * t.price_paise, 0)
}

/** The most of this tier the buyer could hold right now, given the rest of the basket. */
export function maxFor(selection: Selection, tier: PublicTier): number {
  const others = totalTickets(selection) - (selection[tier.id] ?? 0)
  const stock = tier.remaining ?? Infinity
  return Math.max(0, Math.min(MAX_PER_ORDER - others, stock))
}

export function canAdd(selection: Selection, tier: PublicTier): boolean {
  return tier.sale_state === 'on_sale' && (selection[tier.id] ?? 0) < maxFor(selection, tier)
}

export function setQuantity(selection: Selection, tier: PublicTier, quantity: number): Selection {
  const next = { ...selection }
  const clamped = Math.max(0, Math.min(quantity, maxFor(selection, tier)))
  if (clamped === 0) delete next[tier.id]
  else next[tier.id] = clamped
  return next
}

/** "2 × General" for one tier, otherwise "3 tickets". */
export function summaryLabel(selection: Selection, tiers: PublicTier[]): string {
  const chosen = tiers.filter((t) => selection[t.id])
  if (chosen.length === 1) return `${selection[chosen[0].id]} × ${chosen[0].name}`
  const n = totalTickets(selection)
  return `${n} ${n === 1 ? 'ticket' : 'tickets'}`
}

export function bookLabel(selection: Selection): string {
  const n = totalTickets(selection)
  return `Book ${n} ${n === 1 ? 'ticket' : 'tickets'}`
}

/** Said politely to screen readers when the basket changes. */
export function announcement(selection: Selection, tiers: PublicTier[]): string {
  const n = totalTickets(selection)
  if (n === 0) return 'No tickets selected.'
  return `${n} ${n === 1 ? 'ticket' : 'tickets'} selected, total ${formatRupees(totalPaise(selection, tiers))}.`
}

/** Selection as URL params: t=<tier id>:<quantity>, one per tier (kept across login). */
export function toSearchParams(selection: Selection): URLSearchParams {
  const params = new URLSearchParams()
  for (const [id, n] of Object.entries(selection)) {
    if (n > 0) params.append('t', `${id}:${n}`)
  }
  return params
}

/**
 * Read t=<id>:<n> params back, keeping only tiers that exist and are on sale, and never more
 * than the order limit (a hand-edited URL can't get past the rules).
 */
export function fromSearchParams(params: URLSearchParams, tiers: PublicTier[]): Selection {
  let selection: Selection = {}
  for (const raw of params.getAll('t')) {
    const [id, count] = raw.split(':')
    const tier = tiers.find((t) => t.id === id)
    const n = Number(count)
    if (!tier || tier.sale_state !== 'on_sale' || !Number.isInteger(n) || n < 1) continue
    selection = setQuantity(selection, tier, (selection[id] ?? 0) + n)
  }
  return selection
}
