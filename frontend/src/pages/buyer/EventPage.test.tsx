import { QueryClient } from '@tanstack/react-query'
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { PublicEvent, PublicTier } from '@/lib/catalogue'
import { mockApi, renderRoute } from '@/test/renderRoute'

afterEach(() => vi.unstubAllGlobals())

function tier(id: string, name: string, price: number, extra: Partial<PublicTier> = {}) {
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
    ...extra,
  } satisfies PublicTier
}

const EVENT: PublicEvent = {
  slug: 'stand-up-sunday-abc123',
  title: 'Stand-up Sunday',
  category: 'comedy',
  description: 'Five comics trying out new material.',
  venue_name: 'The Chuckle Cellar',
  venue_address: 'Pun Street',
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
  tiers: [
    tier('t-std', 'Standard', 49900),
    tier('t-couch', 'Couch', 89900),
    tier('t-late', 'Late release', 59900, {
      sale_state: 'not_started',
      sale_starts_at: '2027-12-10T04:30:00Z',
      sale_starts_at_local: '2027-12-10T10:00:00',
    }),
    tier('t-early', 'Early bird', 39900, { sale_state: 'ended' }),
  ],
}

const LOGGED_OUT = { status: 401, body: { detail: 'You need to log in.' } }
const URL_ = `/api/events/${EVENT.slug}`

function renderEvent(event: Partial<PublicEvent> = {}, path = `/e/${EVENT.slug}`) {
  mockApi({
    'GET /api/auth/me': LOGGED_OUT,
    'GET /api/auth/providers': { status: 200, body: { google: false } },
    [`GET ${URL_}`]: { status: 200, body: { ...EVENT, ...event } },
  })
  return renderRoute(path)
}

/** The checkout CTA is drawn twice (mobile bar, desktop panel); both must agree. */
function ctas(name: RegExp | string) {
  return screen.getAllByRole('button', { name })
}

test('shows the event with local time, venue link and page title', async () => {
  renderEvent()
  expect(await screen.findByRole('heading', { level: 1, name: 'Stand-up Sunday' })).toBeVisible()
  expect(screen.getByText(/^Sun, 19 Dec( 2027)? · 8:00 PM IST$/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /The Chuckle Cellar/ })).toHaveAttribute(
    'href',
    'https://www.google.com/maps/search/?api=1&query=The%20Chuckle%20Cellar%2C%20Pun%20Street%2C%20Mumbai',
  )
  expect(document.title).toBe('Stand-up Sunday · Pravesh')
})

test('the CTA label and total follow the selection', async () => {
  const user = userEvent.setup()
  renderEvent()
  await screen.findByRole('heading', { level: 1 })
  expect(screen.getAllByText('Add tickets to continue')).toHaveLength(2)

  await user.click(screen.getByRole('button', { name: 'Add Standard ticket' }))
  for (const b of ctas(/Book 1 ticket/)) expect(b).toHaveTextContent('1 × Standard₹499')

  await user.click(screen.getByRole('button', { name: 'Add one more Standard ticket' }))
  await user.click(screen.getByRole('button', { name: 'Add Couch ticket' }))
  for (const b of ctas(/Book 3 tickets/)) expect(b).toHaveTextContent('3 tickets₹1,897')
  expect(screen.getByText('3 tickets selected, total ₹1,897.')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Remove one Standard ticket' }))
  expect(ctas(/Book 2 tickets/)[0]).toHaveTextContent('₹1,398')
})

test('stops at 4 tickets across tiers and says why', async () => {
  const user = userEvent.setup()
  renderEvent()
  await screen.findByRole('heading', { level: 1 })

  await user.click(screen.getByRole('button', { name: 'Add Standard ticket' }))
  await user.click(screen.getByRole('button', { name: 'Add one more Standard ticket' }))
  await user.click(screen.getByRole('button', { name: 'Add one more Standard ticket' }))
  expect(screen.queryByText(/up to 4 tickets/)).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Add Couch ticket' }))

  expect(screen.getByRole('button', { name: 'Add one more Standard ticket' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Add one more Couch ticket' })).toBeDisabled()
  expect(screen.getByText('You can book up to 4 tickets in one order.')).toBeInTheDocument()
  expect(ctas(/Book 4 tickets/)).toHaveLength(2)

  // Taking one away frees a place again.
  await user.click(screen.getByRole('button', { name: 'Remove one Couch ticket' }))
  expect(screen.getByRole('button', { name: 'Add Couch ticket' })).toBeEnabled()
  expect(screen.queryByText(/up to 4 tickets/)).not.toBeInTheDocument()
})

test('tiers not on sale show their state instead of Add', async () => {
  renderEvent()
  await screen.findByRole('heading', { level: 1 })

  const late = screen.getByRole('heading', { name: 'Late release' }).closest('li')!
  expect(within(late).queryByRole('button')).not.toBeInTheDocument()
  expect(
    within(late).getByText(/^On sale from Fri, 10 Dec( 2027)? · 10:00 AM IST$/),
  ).toBeInTheDocument()

  const early = screen.getByRole('heading', { name: 'Early bird' }).closest('li')!
  expect(early).toHaveAttribute('aria-disabled', 'true')
  expect(within(early).queryByRole('button')).not.toBeInTheDocument()
  expect(within(early).getByText('Sales ended')).toBeInTheDocument()

  const standard = screen.getByRole('heading', { name: 'Standard' }).closest('li')!
  expect(within(standard).getByRole('button', { name: 'Add Standard ticket' })).toBeEnabled()
})

test('a cancelled event shows the banner and no booking controls', async () => {
  renderEvent({ status: 'cancelled' })
  expect(await screen.findByText('This event was cancelled')).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Tickets' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Add / })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Book/ })).not.toBeInTheDocument()
  expect(screen.queryByText('Add tickets to continue')).not.toBeInTheDocument()
})

test('an event that has ended says so and takes no bookings', async () => {
  renderEvent({ has_ended: true })
  expect(await screen.findByText('This event has ended')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Add / })).not.toBeInTheDocument()
})

test('logged out, Book goes to login and comes back to the event with the selection', async () => {
  const user = userEvent.setup()
  const router = renderEvent()
  await screen.findByRole('heading', { level: 1 })
  await user.click(screen.getByRole('button', { name: 'Add Couch ticket' }))
  await user.click(screen.getByRole('button', { name: 'Add one more Couch ticket' }))
  await user.click(ctas(/Book 2 tickets/)[0])

  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/login')
  const from = (router.state.location.state as { from: string }).from
  expect(from).toBe(`/e/${EVENT.slug}?t=t-couch%3A2`)

  // Where login sends them back to: the same event, still 2 × Couch.
  await router.navigate(from)
  for (const b of await screen.findAllByRole('button', { name: /Book 2 tickets/ })) {
    expect(b).toHaveTextContent('2 × Couch')
  }
})

test('logged in, Book goes to checkout with the selection', async () => {
  const user = userEvent.setup()
  mockApi({
    'GET /api/auth/me': {
      status: 200,
      body: { id: 'u1', email: 'b@example.com', name: 'B', role: 'buyer' },
    },
    [`GET ${URL_}`]: { status: 200, body: EVENT },
    'POST /api/checkout/quote': {
      status: 200,
      body: {
        items: [
          {
            tier_id: 't-std',
            tier_name: 'Standard',
            quantity: 1,
            unit_price_paise: 49900,
            line_total_paise: 49900,
          },
        ],
        ticket_count: 1,
        subtotal_paise: 49900,
        discount_paise: 0,
        total_paise: 49900,
        promo_code: null,
        currency: 'INR',
      },
    },
  })
  const router = renderRoute(`/e/${EVENT.slug}`)
  await screen.findByRole('heading', { level: 1 })
  await user.click(screen.getByRole('button', { name: 'Add Standard ticket' }))
  await user.click(ctas(/Book 1 ticket/)[0])

  expect(await screen.findByRole('button', { name: 'Reserve ticket' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/checkout')
  expect(router.state.location.search).toBe(`?event=${EVENT.slug}&t=t-std%3A1`)
  expect(screen.getByText('Total for 1 ticket')).toBeInTheDocument()
  expect(document.title).toBe('Checkout · Pravesh')
})

test('an unknown event shows the not-found page', async () => {
  mockApi({
    'GET /api/auth/me': LOGGED_OUT,
    'GET /api/events/nope': { status: 404, body: { detail: 'Event not found.' } },
  })
  renderRoute('/e/nope')
  expect(await screen.findByRole('heading', { name: "We couldn't find that page" })).toBeVisible()
})

test('tiers show sold out and only-N-left from inventory, with the hold note', async () => {
  renderEvent({
    tiers: [
      tier('t-std', 'Standard', 49900, { remaining: 3, low_stock: true }),
      tier('t-couch', 'Couch', 89900, { sale_state: 'sold_out', remaining: 0, low_stock: false }),
      tier('t-pit', 'Pit', 99900, { remaining: 400, low_stock: false }),
    ],
  })
  await screen.findByRole('heading', { level: 1 })
  expect(screen.getByText('Only 3 left')).toBeInTheDocument()
  expect(screen.getByText('Sold out')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Add Couch ticket' })).not.toBeInTheDocument()
  expect(screen.queryByText(/Only 400 left/)).not.toBeInTheDocument()
  // Under both CTAs (mobile bar and desktop panel).
  expect(screen.getAllByText('We hold your seats for 10 minutes while you pay')).toHaveLength(2)
})

test('a failed load offers Try again, and focus moves to the event once it loads', async () => {
  const user = userEvent.setup()
  let calls = 0
  mockApi({
    'GET /api/auth/me': LOGGED_OUT,
    'GET /api/auth/providers': { status: 200, body: { google: false } },
    'GET /api/site': { status: 200, body: { demo_mode: false } },
    [`GET ${URL_}`]: () =>
      ++calls === 1
        ? { status: 500, body: { detail: 'Something went wrong on our side.' } }
        : { status: 200, body: EVENT },
  })
  renderRoute(`/e/${EVENT.slug}`)

  expect(await screen.findByRole('alert')).toHaveTextContent("We couldn't load this event")
  const retry = screen.getByRole('button', { name: 'Try again' })
  await user.click(retry)
  const heading = await screen.findByRole('heading', { level: 1, name: 'Stand-up Sunday' })
  await vi.waitFor(() => expect(document.activeElement).not.toBe(document.body))
  expect(heading.closest('main')?.contains(document.activeElement)).toBe(true)
})

test('a failed background refresh keeps the event on screen', async () => {
  let calls = 0
  mockApi({
    'GET /api/auth/me': LOGGED_OUT,
    'GET /api/auth/providers': { status: 200, body: { google: false } },
    'GET /api/site': { status: 200, body: { demo_mode: false } },
    [`GET ${URL_}`]: () =>
      ++calls === 1 ? { status: 200, body: EVENT } : { status: 500, body: { detail: 'Down.' } },
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  renderRoute(`/e/${EVENT.slug}`, client)
  await screen.findByRole('heading', { level: 1, name: 'Stand-up Sunday' })
  await client.refetchQueries({ queryKey: ['public-event', EVENT.slug] })
  expect(calls).toBe(2)
  expect(screen.getByRole('heading', { level: 1, name: 'Stand-up Sunday' })).toBeInTheDocument()
  expect(screen.queryByText("We couldn't load this event")).not.toBeInTheDocument()
})
