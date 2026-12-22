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
  venue_name: 'Neem Tree Courtyard',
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
      venue_name: 'Neem Tree Courtyard',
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
    'POST /api/orders/o1/pay': {
      status: 503,
      body: { detail: 'Payments aren’t set up yet.', code: 'payments_not_configured' },
    },
  })
  renderRoute('/checkout?order=o1')
  const timer = await screen.findByRole('timer')
  expect(timer).toHaveTextContent('09:59')
  expect(timer).not.toHaveClass('text-urgency')

  // No Razorpay keys on the server: a clear message, and the hold carries on.
  await user.click(screen.getByRole('button', { name: 'Pay ₹998' }))
  expect(await screen.findByText('Payments aren’t set up yet')).toBeInTheDocument()
  expect(screen.getByRole('timer')).toBeInTheDocument()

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
      body: [
        order(),
        order({ id: 'o0', status: 'expired', total_paise: 149900 }),
        order({ id: 'o2', status: 'paid' }),
        order({ id: 'o3', status: 'refunded' }),
      ],
    },
  })
  renderRoute('/account')
  const list = await screen.findByRole('region', { name: 'Your orders' })
  const rows = await within(list).findAllByRole('listitem')
  expect(rows).toHaveLength(4)
  expect(rows[0]).toHaveTextContent('Monsoon Gig')
  expect(rows[0]).toHaveTextContent('2 × General')
  expect(rows[0]).toHaveTextContent('₹998')
  expect(rows[0]).toHaveTextContent('On hold')
  expect(within(rows[0]).getByRole('link')).toHaveAttribute('href', '/checkout?order=o1')
  expect(rows[1]).toHaveTextContent('Hold expired')
  expect(rows[2]).toHaveTextContent('Paid')
  expect(within(rows[2]).getByRole('link')).toHaveAttribute('href', '/checkout?order=o2')
  expect(rows[3]).toHaveTextContent('Refunded')
})

// --- Payment (Razorpay Checkout is replaced by a fake; the server decides "paid") ---------

const PAY_OPTIONS = {
  order_id: 'o1',
  key_id: 'rzp_test_abc',
  razorpay_order_id: 'order_rzp1',
  amount: 99800,
  currency: 'INR',
  name: 'Pravesh',
  description: 'Monsoon Gig',
  prefill: { name: 'B', email: 'b@example.com' },
  timeout: 599,
}

type FakeOptions = Record<string, unknown> & {
  handler: (r: unknown) => void
  modal: { ondismiss: () => void }
}

/** A stand-in for window.Razorpay. `behave` runs when Checkout opens. */
function fakeCheckout(
  behave: (options: FakeOptions, fail: (r: unknown) => void) => void,
): FakeOptions[] {
  const opened: FakeOptions[] = []
  class FakeRazorpay {
    private failed: (r: unknown) => void = () => undefined
    private options: FakeOptions
    constructor(options: FakeOptions) {
      this.options = options
      opened.push(options)
    }
    on(_event: string, handler: (r: unknown) => void) {
      this.failed = handler
    }
    open() {
      setTimeout(() => behave(this.options, this.failed), 0)
    }
  }
  vi.stubGlobal('Razorpay', FakeRazorpay)
  return opened
}

test('paying opens Checkout and waits for the server to confirm', async () => {
  const user = userEvent.setup()
  const opened = fakeCheckout((options) =>
    options.handler({
      razorpay_payment_id: 'pay_1',
      razorpay_order_id: 'order_rzp1',
      razorpay_signature: 'sig',
    }),
  )
  let verified: unknown = null
  let readsAfterVerify = 0
  const api = mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': () => {
      if (verified) readsAfterVerify += 1
      // Razorpay hasn't captured it at first: the page keeps asking until "paid".
      return {
        status: 200,
        body:
          readsAfterVerify >= 3
            ? order({ status: 'paid', paid_at: '2026-12-16T10:01:00Z' })
            : order(),
      }
    },
    'POST /api/orders/o1/pay': { status: 200, body: PAY_OPTIONS },
    'POST /api/payments/verify': (init) => {
      verified = JSON.parse(String(init?.body))
      return { status: 200, body: { order_id: 'o1', status: 'processing' } }
    },
    'GET /api/me/orders': { status: 200, body: [] },
    'GET /api/events/gig': { status: 200, body: EVENT },
  })
  renderRoute('/checkout?order=o1')

  await user.click(await screen.findByRole('button', { name: 'Pay ₹998' }))

  expect(await screen.findByText('Confirming your payment…')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Cancel and release seats' })).not.toBeInTheDocument()
  expect(opened).toHaveLength(1)
  expect(opened[0]).toMatchObject({
    key: 'rzp_test_abc',
    order_id: 'order_rzp1',
    amount: 99800,
    currency: 'INR',
    name: 'Pravesh',
    description: 'Monsoon Gig',
    prefill: { name: 'B', email: 'b@example.com' },
    theme: { color: '#D4A853' },
    timeout: 599,
  })
  expect(verified).toEqual({
    razorpay_payment_id: 'pay_1',
    razorpay_order_id: 'order_rzp1',
    razorpay_signature: 'sig',
  })

  const heading = await screen.findByRole('heading', { name: 'You’re in!' }, { timeout: 8_000 })
  expect(heading).toHaveFocus()
  expect(screen.getByRole('link', { name: 'View your tickets' })).toHaveAttribute(
    'href',
    '/tickets',
  )
  expect(screen.getByText('Paid for 2 tickets')).toBeInTheDocument()
  expect(readsAfterVerify).toBeGreaterThanOrEqual(3)
  // The browser never told the server "paid"; only verify (a server-side check) was sent.
  const posts = api.mock.calls.filter(([, init]) => init?.method === 'POST')
  expect(posts.map(([url]) => new URL(String(url), 'http://x').pathname)).toEqual([
    '/api/orders/o1/pay',
    '/api/payments/verify',
  ])
}, 15_000)

test('closing Checkout keeps the hold so you can pay again', async () => {
  const user = userEvent.setup()
  fakeCheckout((options) => options.modal.ondismiss())
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order() },
    'POST /api/orders/o1/pay': { status: 200, body: PAY_OPTIONS },
  })
  renderRoute('/checkout?order=o1')

  await user.click(await screen.findByRole('button', { name: 'Pay ₹998' }))

  expect(await screen.findByText('Payment window closed')).toBeInTheDocument()
  expect(screen.getByRole('timer')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Pay ₹998' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Cancel and release seats' })).toBeEnabled()
})

test('a failed payment says why and keeps the hold', async () => {
  const user = userEvent.setup()
  fakeCheckout((options, fail) => {
    fail({ error: { description: 'Your card was declined.' } })
    options.modal.ondismiss()
  })
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order() },
    'POST /api/orders/o1/pay': { status: 200, body: PAY_OPTIONS },
  })
  renderRoute('/checkout?order=o1')

  await user.click(await screen.findByRole('button', { name: 'Pay ₹998' }))

  expect(await screen.findByText('The payment didn’t go through')).toBeInTheDocument()
  expect(screen.getByText(/Your card was declined\./)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Pay ₹998' })).toBeEnabled()
})

test('a paid order shows the confirmation', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order({ status: 'paid' }) },
    'GET /api/me/orders': { status: 200, body: [] },
    'GET /api/events/gig': { status: 200, body: EVENT },
  })
  renderRoute('/checkout?order=o1')
  expect(await screen.findByRole('heading', { name: 'You’re in!' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'View your tickets' })).toHaveAttribute(
    'href',
    '/tickets',
  )
  expect(screen.getByRole('link', { name: 'See your orders' })).toHaveAttribute('href', '/account')
  expect(screen.queryByRole('timer')).not.toBeInTheDocument()
})

test('a late payment whose seats had gone shows the refund', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order({ status: 'refund_pending' }) },
    'GET /api/me/orders': { status: 200, body: [] },
    'GET /api/events/gig': { status: 200, body: EVENT },
  })
  renderRoute('/checkout?order=o1')
  expect(await screen.findByText('Your payment is being refunded')).toBeInTheDocument()
  expect(screen.getByText(/refunding ₹998 in full/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Pay/ })).not.toBeInTheDocument()
})

// --- Demo mode (D-077) ---------------------------------------------------------------------

const DEMO = { 'GET /api/site': { status: 200, body: { demo_mode: true } } }

test('on the demo site the hold page links to Razorpay’s test details', async () => {
  mockApi({
    ...DEMO,
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order() },
    'GET /api/events/gig': { status: 200, body: EVENT },
  })
  renderRoute('/checkout?order=o1')
  expect(await screen.findByRole('note')).toHaveTextContent(
    'Demo site: events aren’t real and no money is charged.',
  )
  const link = await screen.findByRole('link', { name: /test card or UPI details/ })
  expect(link).toHaveAttribute(
    'href',
    'https://razorpay.com/docs/payments/payments/test-card-details',
  )
  expect(link).toHaveAttribute('target', '_blank')
})

test('on the demo site the confirmation says emails may not arrive', async () => {
  mockApi({
    ...DEMO,
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order({ status: 'paid' }) },
    'GET /api/me/orders': { status: 200, body: [] },
    'GET /api/events/gig': { status: 200, body: EVENT },
  })
  renderRoute('/checkout?order=o1')
  expect(
    await screen.findByText(
      /Emails may not arrive on this demo site, but your tickets are always in My tickets/,
    ),
  ).toBeInTheDocument()
})

test('without demo mode there is no notice, hint or email caveat', async () => {
  mockApi({
    'GET /api/site': { status: 200, body: { demo_mode: false } },
    'GET /api/auth/me': ME,
    'GET /api/orders/o1': { status: 200, body: order({ status: 'paid' }) },
    'GET /api/me/orders': { status: 200, body: [] },
    'GET /api/events/gig': { status: 200, body: EVENT },
  })
  renderRoute('/checkout?order=o1')
  await screen.findByRole('heading', { name: 'You’re in!' })
  expect(screen.queryByRole('note')).not.toBeInTheDocument()
  expect(screen.queryByText(/demo site/i)).not.toBeInTheDocument()
})
