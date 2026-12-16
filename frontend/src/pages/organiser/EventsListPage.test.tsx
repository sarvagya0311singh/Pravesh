import { screen, within } from '@testing-library/react'

import { mockApi, renderRoute } from '@/test/renderRoute'

afterEach(() => vi.unstubAllGlobals())

test('lists events with local date, status, tiers and tickets', async () => {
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
  })
  renderRoute('/organiser')

  const row = (await screen.findByRole('link', { name: 'Stand-up Night' })).closest('tr')!
  const cells = within(row)
  expect(cells.getByText('Comedy')).toBeInTheDocument()
  expect(cells.getByText('Mon, 20 Dec 2027 · 8:00 PM IST')).toBeInTheDocument()
  expect(cells.getByText('Published')).toBeInTheDocument()
  expect(row).toHaveTextContent('12,500 / 1,00,000')
  expect(screen.getByRole('link', { name: 'Create event' })).toHaveAttribute(
    'href',
    '/organiser/events/new',
  )
})
