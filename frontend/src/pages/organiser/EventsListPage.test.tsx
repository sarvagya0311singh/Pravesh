import { screen, within } from '@testing-library/react'

import { mockApi, renderRoute, stubPhone } from '@/test/renderRoute'

afterEach(() => vi.unstubAllGlobals())

function mockList() {
  mockApi({
    'GET /api/auth/me': {
      status: 200,
      body: {
        id: 'u1',
        email: 'org@example.com',
        name: 'Org',
        role: 'organiser',
        organiser_name: 'Live Co',
        email_verified: false,
        has_password: true,
      },
    },
    'GET /api/organiser/events': {
      status: 200,
      body: [
        {
          id: 'ev1',
          slug: 'stand-up-night-abc123',
          title: 'Stand-up Night',
          category: 'comedy',
          city: 'Mumbai',
          timezone: 'Asia/Kolkata',
          starts_at: '2027-12-20T14:30:00Z',
          starts_at_local: '2027-12-20T20:00:00',
          capacity: 100000,
          status: 'published',
          tier_count: 2,
          total_quantity: 12500,
        },
      ],
    },
    'GET /api/organiser/overview': {
      status: 200,
      body: {
        events: [
          {
            id: 'ev1',
            slug: 'stand-up-night-abc123',
            title: 'Stand-up Night',
            status: 'published',
            starts_at: '2027-12-20T14:30:00Z',
            timezone: 'Asia/Kolkata',
            sold: 1240,
            capacity: 12500,
            net_paise: 185576200,
            upcoming: true,
          },
        ],
        upcoming: { events: 1, sold: 1240, capacity: 12500, net_paise: 185576200 },
      },
    },
  })
}

test('lists events with local date, status, tiers and tickets', async () => {
  mockList()
  renderRoute('/organiser')

  const row = (await screen.findByRole('link', { name: 'Stand-up Night' })).closest('tr')!
  const cells = within(row)
  expect(cells.getByText('Comedy')).toBeInTheDocument()
  expect(cells.getByText('Mon, 20 Dec 2027 · 8:00 PM IST')).toBeInTheDocument()
  expect(cells.getByText('Published')).toBeInTheDocument()
  expect(row).toHaveTextContent('1,240 / 12,500')
  expect(row).toHaveTextContent('₹18,55,762')
  expect(cells.getByRole('link', { name: 'Dashboard for Stand-up Night' })).toHaveAttribute(
    'href',
    '/organiser/events/ev1/dashboard',
  )
  const upcoming = await screen.findByRole('region', { name: 'Upcoming events' })
  expect(upcoming).toHaveTextContent('Net revenue₹18,55,762')
  expect(screen.getByRole('link', { name: 'Create event' })).toHaveAttribute(
    'href',
    '/organiser/events/new',
  )
})

test('on a phone, each event is a card: title, status, labelled values, Dashboard', async () => {
  stubPhone()
  mockList()
  renderRoute('/organiser')

  const list = await screen.findByRole('list', { name: 'Your events' })
  const card = within(list).getByRole('listitem')
  expect(card).toHaveTextContent(/^Stand-up NightComedyPublished/)
  expect(card).toHaveTextContent('DateMon, 20 Dec 2027 · 8:00 PM IST')
  expect(card).toHaveTextContent('Sold1,240 / 12,500')
  expect(card).toHaveTextContent('Net revenue₹18,55,762')
  expect(within(card).getByRole('link', { name: 'Dashboard for Stand-up Night' })).toHaveAttribute(
    'href',
    '/organiser/events/ev1/dashboard',
  )
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})
