import {
  clearHoldKey,
  clockOffset,
  formatCountdown,
  holdKeyFor,
  msLeft,
  requestedItems,
  spokenCountdown,
  type CheckoutBody,
} from '@/lib/checkout'
import type { PublicTier } from '@/lib/catalogue'

afterEach(() => sessionStorage.clear())

test('formatCountdown shows mm:ss, rounding up, never negative', () => {
  expect(formatCountdown(600_000)).toBe('10:00')
  expect(formatCountdown(599_001)).toBe('10:00')
  expect(formatCountdown(599_000)).toBe('09:59')
  expect(formatCountdown(61_000)).toBe('01:01')
  expect(formatCountdown(999)).toBe('00:01')
  expect(formatCountdown(0)).toBe('00:00')
  expect(formatCountdown(-5_000)).toBe('00:00')
})

test('spokenCountdown reads naturally', () => {
  expect(spokenCountdown(125_000)).toBe('2 minutes 5 seconds')
  expect(spokenCountdown(60_000)).toBe('1 minute')
  expect(spokenCountdown(1_000)).toBe('1 second')
  expect(spokenCountdown(0)).toBe('0 seconds')
})

test('time left uses the server clock, not the device clock', () => {
  // The phone is 3 minutes fast: its "now" is ahead of the server's.
  const device = Date.parse('2026-12-16T10:03:00Z')
  const offset = clockOffset('2026-12-16T10:00:00Z', device)
  expect(offset).toBe(-180_000)
  expect(msLeft('2026-12-16T10:10:00Z', offset, device)).toBe(600_000)
  expect(msLeft('2026-12-16T10:10:00Z', offset, device + 600_000)).toBe(0)
  expect(msLeft('2026-12-16T10:10:00Z', offset, device + 700_000)).toBe(0)
  expect(clockOffset('not a date', device)).toBe(0)
})

test('the idempotency key is reused for the same selection until the hold succeeds', () => {
  const body: CheckoutBody = {
    event_slug: 'gig',
    items: [{ tier_id: 'a', quantity: 2 }],
    promo_code: null,
  }
  const first = holdKeyFor(body)
  expect(holdKeyFor({ ...body, items: [{ tier_id: 'a', quantity: 2 }] })).toBe(first)
  expect(holdKeyFor({ ...body, promo_code: 'HALF' })).not.toBe(first)
  expect(holdKeyFor({ ...body, items: [{ tier_id: 'a', quantity: 3 }] })).not.toBe(first)
  clearHoldKey(body)
  expect(holdKeyFor(body)).not.toBe(first)
})

test('requestedItems keeps sold-out tiers (the server explains) but drops unknown ones', () => {
  const tiers = [
    { id: 'a', sale_state: 'on_sale' },
    { id: 'b', sale_state: 'sold_out' },
  ] as PublicTier[]
  const params = new URLSearchParams('t=b:2&t=x:1&t=a:1&t=a:1&t=a:zero')
  expect(requestedItems(params, tiers)).toEqual([
    { tier_id: 'a', quantity: 2 },
    { tier_id: 'b', quantity: 2 },
  ])
})
