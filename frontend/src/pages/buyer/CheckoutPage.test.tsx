import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { PublicEvent, PublicTier } from '@/lib/catalogue'
import type { Order, Quote } from '@/lib/checkout'
import { mockApi, renderRoute } from '@/test/renderRoute'

afterEach(() => {
  vi.unstubAllGlobals()
  sessionStorage.clear()
})

function tier(id: string, name: string, price: number): PublicTier {
  return {
    id,
    name,
    description: '',
    price_paise: price,
    sale_state: 'on_sale',
    sale_starts_at: null,
    sale_starts_at_local: null,
    sale_ends_at: null,
    sale_ends_at_local: null,
    remaining: 50,
    low_stock: false,
  }
}

const EVENT: PublicEvent = {
  slug: 'gig',
  title: 'Monsoon Gig',
  category: 'concert',
  description: '',
  venue_name: 'Blue Frog',
  venue_address: '',
  city: 'Mumbai',
  timezone: 'Asia/Kolkata',
  starts_at: '2027-12-19T14:30:00Z',
  starts_at_local: '2027-12-19T20:00:00',
  ends_at: '2027-12-19T16:30:00Z',
  ends_at_local: '2027-12-19T22:00:00',
  status: 'published',
  has_ended: false,
  is_preview: false,
  cover_url: null,
  price_from_paise: 49900,
  tiers: [tier('t-gen', 'General', 49900), tier('t-vip', 'VIP', 149900)],
}

const ME = {
  status: 200,
  body: { id: 'u1', email: 'b@example.com', name: 'B', role: 'buyer' },
}

function quote(promo: string | null): Quote {
  const subtotal = 2 * 49900
  const discount = promo ? 49900 : 0
  return {
    items: [
      {
        tier_id: 't-gen',
        tier_name: 'General',
        quantity: 2,
        unit_price_paise: 49900,
        line_total_paise: subtotal,
      },
    ],
    ticket_count: 2,
    subtotal_paise: subtotal,
    discount_paise: discount,
    total_paise: subtotal - discount,
    promo_code: promo,
    currency: 'INR',
  }
}

function order(extra: Partial<Order> = {}): Order {
  return {
    ...quote(null),
    id: 'o1',
    status: 'pending_payment',
    server_now: '2026-12-16T10:00:00Z',
    hold_expires_at: '2026-12-16T10:09:59Z',
    created_at: '2026-12-16T10:00:00Z',
    paid_at: null,
    cancelled_at: null,
    event: {
      slug: 'gig',
      title: 'Monsoon Gig',
      starts_at: EVENT.starts_at,
      timezone: EVENT.timezone,
      venue_name: 'Blue Frog',
      city: 'Mumbai',
    },
    ...extra,
  }
}

function bodyOf(init: RequestInit | undefined) {
  return JSON.parse(String(init?.body)) as { promo_code?: string | null }
}

const SELECTION = '/checkout?event=gig&t=t-gen:2'

test('the promo field shows the discount from the quote', async () => {
  const user = userEvent.setup()
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/events/gig': { status: 200, body: EVENT },
    'POST /api/checkout/quote': (init) => {
      const code = bodyOf(init).promo_code
      if (code === 'NOPE') {
        return {
          status: 422,
          body: {
            detail: [{ loc: ['body', 'promo_code'], msg: 'NOPE isn’t a code for this event.' }],
          },
        }
      }
      return { status: 200, body: quote(code ?? null) }
    },
  })
  renderRoute(SELECTION)
  expect(await screen.findByText('Total for 2 tickets')).toBeInTheDocument()
  expect(screen.getAllByText('₹998')).toHaveLength(2) // the line and the total

  await user.click(screen.getByRole('button', { name: 'Have a promo code?' }))
  await user.type(screen.getByLabelText('Promo code'), 'nope')
  await user.click(screen.getByRole('button', { name: 'Apply' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('NOPE isn’t a code for this event.')

  await user.clear(screen.getByLabelText('Promo code'))
  await user.type(screen.getByLabelText('Promo code'), 'half')
  await user.click(screen.getByRole('button', { name: 'Apply' }))
  expect(await screen.findByText('HALF')).toBeInTheDocument()
  expect(screen.getByText('HALF').parentElement).toHaveTextContent('Code HALF applied')
  expect(screen.getByText('Discount (HALF)')).toBeInTheDocument()
  expect(screen.getByText('−₹499')).toBeInTheDocument()
  expect(screen.getByText('Total for 2 tickets').nextSibling).toHaveTextContent('₹499')
})

test('a sold-out answer is shown next to the right tier', async () => {
  const user = userEvent.setup()
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/events/gig': { status: 200, body: EVENT },
    'POST /api/checkout/quote': { status: 200, body: quote(null) },
    'POST /api/checkout/holds': {
      status: 409,
      body: {
        detail: [
          { loc: ['body', 'items', 't-gen'], msg: 'Only 1 left for General.', type: 'value_error' },
        ],
      },
    },
  })
  renderRoute(SELECTION)
  await user.click(await screen.findByRole('button', { name: 'Reserve tickets' }))
  const line = (await screen.findByText('Only 1 left for General.')).closest('li')!
  expect(within(line).getByText('2 × General')).toBeInTheDocument()
})

test('a retry after a lost answer sends the same Idempotency-Key', async () => {
  const user = userEvent.setup()
  const keys: string[] = []
  let attempt = 0
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/events/gig': { status: 200, body: EVENT },
    'POST /api/checkout/quote': { status: 200, body: quote(null) },
    'POST /api/checkout/holds': (init) => {
      keys.push((init?.headers as Record<string, string>)['Idempotency-Key'])
      attempt += 1
      return attempt === 1 ? { status: 502 } : { status: 201, body: order() }
    },
    'GET /api/orders/o1': { status: 200, body: order() },
  })
  const router = renderRoute(SELECTION)
  await user.click(await screen.findByRole('button', { name: 'Reserve tickets' }))
  expect(await screen.findByText(/couldn't reach Pravesh/)).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Reserve tickets' }))

  expect(await screen.findByRole('heading', { name: 'Your seats are held' })).toBeInTheDocument()
  expect(keys).toHaveLength(2)
  expect(keys[0]).toMatch(/.{8,}/)
  expect(keys[1]).toBe(keys[0])
  expect(router.state.location.search).toBe('?order=o1')
})

test('the hold counts down by server time and offers pay and cancel', async () => {
  const user = userEvent.setup()
  // The device clock is far off; the countdown still starts from the server's 9:59.
  vi.spyOn(Date, 'now').mockReturnValue(Date.parse('2030-01-01T00:00:00Z'))
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order() },
    'POST /api/orders/o1/cancel': { status: 200, body: order({ status: 'cancelled' }) },
  })
  renderRoute('/checkout?order=o1')
  const timer = await screen.findByRole('timer')
  expect(timer).toHaveTextContent('09:59')
  expect(timer).not.toHaveClass('text-urgency')

  await user.click(screen.getByRole('button', { name: 'Pay ₹998' }))
  expect(screen.getByText('Payment arrives in the next update')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Cancel and release seats' }))
  expect(await screen.findByText('Order cancelled')).toBeInTheDocument()
  expect(screen.queryByRole('timer')).not.toBeInTheDocument()
  vi.restoreAllMocks()
})

test('the last two minutes are orange', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': {
      status: 200,
      body: order({ hold_expires_at: '2026-12-16T10:01:30Z' }),
    },
  })
  renderRoute('/checkout?order=o1')
  const timer = await screen.findByRole('timer')
  expect(timer).toHaveTextContent('01:30')
  expect(timer).toHaveClass('text-urgency')
})

test('when the hold runs out the seats are released and you can try again', async () => {
  // Time is already up but the server still says pending (its clock is a moment behind):
  // the page keeps asking until the server answers "expired".
  let calls = 0
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': () => {
      calls += 1
      return {
        status: 200,
        body:
          calls < 3
            ? order({ hold_expires_at: '2026-12-16T10:00:00Z' })
            : order({ status: 'expired' }),
      }
    },
  })
  renderRoute('/checkout?order=o1')
  expect(
    await screen.findByText('Your hold expired, so your seats were released'),
  ).toBeInTheDocument()
  expect(screen.queryByRole('timer')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Pay/ })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Try again' })).toHaveAttribute(
    'href',
    '/checkout?event=gig&t=t-gen%3A2',
  )
  await waitFor(() => expect(calls).toBe(3), { timeout: 5_000 })
  await new Promise((r) => setTimeout(r, 2_500))
  expect(calls).toBe(3) // stops once the server says expired
}, 10_000)

test('your orders on the account page', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/me/orders': {
      status: 200,
      body: [order(), order({ id: 'o0', status: 'expired', total_paise: 149900 })],
    },
  })
  renderRoute('/account')
  const list = await screen.findByRole('region', { name: 'Your orders' })
  const rows = await within(list).findAllByRole('listitem')
  expect(rows).toHaveLength(2)
  expect(rows[0]).toHaveTextContent('Monsoon Gig')
  expect(rows[0]).toHaveTextContent('2 × General')
  expect(rows[0]).toHaveTextContent('₹998')
  expect(rows[0]).toHaveTextContent('On hold')
  expect(within(rows[0]).getByRole('link')).toHaveAttribute('href', '/checkout?order=o1')
  expect(rows[1]).toHaveTextContent('Hold expired')
})
