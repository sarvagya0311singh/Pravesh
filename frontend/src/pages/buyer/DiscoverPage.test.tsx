import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { PublicEventCard } from '@/lib/catalogue'
import { mockApi, renderRoute } from '@/test/renderRoute'

afterEach(() => vi.unstubAllGlobals())

const CARD: PublicEventCard = {
  slug: 'sufi-nights-abc123',
  title: 'Sufi Nights at the Fort',
  category: 'concert',
  venue_name: 'Moonlit Ramparts Amphitheatre',
  city: 'Jodhpur',
  timezone: 'Asia/Kolkata',
  starts_at: '2027-12-24T14:00:00Z',
  starts_at_local: '2027-12-24T19:30:00',
  ends_at: '2027-12-24T17:00:00Z',
  cover_url: null,
  price_from_paise: 149900,
  sale_opens_at: null,
}

test('lists events as poster cards and filters by city through the API', async () => {
  const user = userEvent.setup()
  const requests: string[] = []
  const fetch = mockApi({
    'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
    'GET /api/events/filters': {
      status: 200,
      body: { cities: ['Jodhpur', 'Mumbai'], categories: ['concert'] },
    },
    'GET /api/events': { status: 200, body: { items: [CARD], next_cursor: null } },
  })
  renderRoute('/')

  const card = await screen.findByRole('link', { name: /Sufi Nights at the Fort/ })
  expect(card).toHaveAttribute('href', '/e/sufi-nights-abc123')
  expect(card).toHaveTextContent('From ₹1,499')
  expect(card).toHaveTextContent(/Fri, 24 Dec( 2027)? · 7:30 PM IST/)
  expect(screen.getByRole('link', { name: 'Log in' })).toBeInTheDocument()
  expect(document.title).toBe("What's on · Pravesh")

  await user.click(await screen.findByRole('button', { name: 'Mumbai' }))
  expect(screen.getByRole('button', { name: 'Mumbai' })).toHaveAttribute('aria-pressed', 'true')
  for (const [input] of fetch.mock.calls) requests.push(String(input))
  expect(requests).toContain('/api/events?city=Mumbai')
})

test('explains an empty result and offers to clear the filters', async () => {
  mockApi({
    'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
    'GET /api/events/filters': { status: 200, body: { cities: [], categories: [] } },
    'GET /api/events': { status: 200, body: { items: [], next_cursor: null } },
  })
  renderRoute('/?q=opera')
  expect(await screen.findByText('No events match these filters')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Clear filters' })).toBeInTheDocument()
})

test('the venue line reads "venue · city"; only the venue is clamped, so the city always shows', async () => {
  mockApi({
    'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
    'GET /api/events/filters': { status: 200, body: { cities: [], categories: [] } },
    'GET /api/events': { status: 200, body: { items: [CARD], next_cursor: null } },
  })
  renderRoute('/')
  const card = await screen.findByRole('link', { name: /Sufi Nights at the Fort/ })
  expect(card).toHaveTextContent('Moonlit Ramparts Amphitheatre · Jodhpur')
  const venue = within(card).getByText('Moonlit Ramparts Amphitheatre')
  expect(venue).toHaveClass('line-clamp-2')
  expect(within(card).getByText('· Jodhpur', { exact: false })).toHaveClass('shrink-0')
})
