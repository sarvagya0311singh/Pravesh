import type { PublicTier } from './catalogue'
import {
  bookLabel,
  canAdd,
  fromSearchParams,
  MAX_PER_ORDER,
  maxFor,
  setQuantity,
  summaryLabel,
  toSearchParams,
  totalPaise,
  totalTickets,
} from './selection'

function tier(id: string, overrides: Partial<PublicTier> = {}): PublicTier {
  return {
    id,
    name: id,
    description: '',
    price_paise: 49900,
    sale_state: 'on_sale',
    sale_starts_at: null,
    sale_starts_at_local: null,
    sale_ends_at: null,
    sale_ends_at_local: null,
    ...overrides,
  }
}

const general = tier('General', { price_paise: 49900 })
const vip = tier('VIP', { price_paise: 199900 })

test('the order limit of 4 counts every tier together', () => {
  expect(MAX_PER_ORDER).toBe(4)
  let s = setQuantity({}, general, 3)
  expect(canAdd(s, vip)).toBe(true)
  expect(maxFor(s, vip)).toBe(1)
  s = setQuantity(s, vip, 5) // asks for 5, gets the 1 that fits
  expect(s).toEqual({ General: 3, VIP: 1 })
  expect(totalTickets(s)).toBe(4)
  expect(canAdd(s, general)).toBe(false)
  expect(canAdd(s, vip)).toBe(false)
})

test('removing to zero drops the tier from the selection', () => {
  expect(setQuantity({ General: 1 }, general, 0)).toEqual({})
})

test('totals and labels', () => {
  const s = { General: 2, VIP: 1 }
  expect(totalPaise(s, [general, vip])).toBe(2 * 49900 + 199900)
  expect(summaryLabel({ General: 2 }, [general, vip])).toBe('2 × General')
  expect(summaryLabel(s, [general, vip])).toBe('3 tickets')
  expect(bookLabel({ General: 1 })).toBe('Book 1 ticket')
  expect(bookLabel(s)).toBe('Book 3 tickets')
})

test('only tiers on sale can be added', () => {
  expect(canAdd({}, tier('Later', { sale_state: 'not_started' }))).toBe(false)
  expect(canAdd({}, tier('Gone', { sale_state: 'ended' }))).toBe(false)
  expect(canAdd({}, tier('Future state', { sale_state: 'sold_out' }))).toBe(false)
})

test('remaining stock (from Milestone 5) also caps a tier', () => {
  const scarce = tier('Scarce', { remaining: 2 })
  expect(maxFor({}, scarce)).toBe(2)
  expect(setQuantity({}, scarce, 4)).toEqual({ Scarce: 2 })
})

test('selection survives a round trip through the URL, and the URL cannot break the rules', () => {
  const tiers = [general, vip, tier('Later', { sale_state: 'not_started' })]
  const params = toSearchParams({ General: 2, VIP: 1 })
  expect(params.toString()).toBe('t=General%3A2&t=VIP%3A1')
  expect(fromSearchParams(params, tiers)).toEqual({ General: 2, VIP: 1 })

  const tampered = new URLSearchParams('t=General:9&t=VIP:3&t=Later:1&t=Unknown:1&t=VIP:x')
  expect(fromSearchParams(tampered, tiers)).toEqual({ General: 4 })
})
