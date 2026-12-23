import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderRoute, stubPhone } from '@/test/renderRoute'

afterEach(() => vi.unstubAllGlobals())

const ME = {
  status: 200,
  body: {
    id: 'u1',
    email: 'org@example.com',
    name: 'Org',
    role: 'organiser',
    organiser_name: 'Live Co',
    email_verified: true,
    has_password: true,
  },
}

const DASH = {
  event: {
    id: 'ev1',
    slug: 'stand-up-night',
    title: 'Stand-up Night',
    status: 'published',
    starts_at: '2027-12-20T14:30:00Z',
    ends_at: '2027-12-20T17:30:00Z',
    timezone: 'Asia/Kolkata',
    has_started: false,
    refund_returns_seats: true,
  },
  tiers: [
    {
      id: 't1',
      name: 'Front row',
      price_paise: 49900,
      quantity: 10,
      sold: 1,
      held: 0,
      remaining: 9,
    },
  ],
  totals: { quantity: 10, sold: 1, held: 0, remaining: 9 },
  money: { gross_paise: 49900, refunded_paise: 0, refunding_paise: 0, net_paise: 49900 },
  orders_by_status: [],
  sales_by_day: [],
  checkin: { checked_in: 0, total: 1, tiers: [], recent: [] },
  recent_orders: [],
  refunds: { pending: 0, refunded: 0, failed: [] },
}

const ROW = {
  id: 'tk1',
  code: 'XJWJ-GC8C',
  tier_id: 't1',
  tier_name: 'Front row',
  status: 'used',
  void_reason: null,
  checked_in_at: '2027-12-20T14:12:00Z',
  checked_in_by: 'Ravi Kumar',
  buyer_name: 'Asha Rao',
  buyer_email: 'asha@example.com',
  order_id: 'o1',
  order_ref: '3F9A1C2B',
  order_status: 'paid',
  order_total_paise: 49900,
  order_tickets: 1,
  paid_at: '2027-12-03T10:00:00Z',
}

test('attendees list rows, searches on the server and links the CSV exports', async () => {
  const api = mockApi({
    'GET /api/auth/me': ME,
    'GET /api/organiser/events/ev1/dashboard': { status: 200, body: DASH },
    'GET /api/organiser/events/ev1/attendees': {
      status: 200,
      body: { items: [ROW], total: 1, page: 1, per_page: 50 },
    },
  })
  renderRoute('/organiser/events/ev1/attendees')

  const row = (await screen.findByText('XJWJ-GC8C')).closest('tr')!
  expect(within(row).getByText('Asha Rao')).toBeInTheDocument()
  expect(within(row).getByText('asha@example.com')).toBeInTheDocument()
  expect(row).toHaveTextContent('Checked in')
  expect(row).toHaveTextContent('7:42 PM · Ravi Kumar')
  expect(within(row).getByRole('button', { name: 'Refund order 3F9A1C2B' })).toBeInTheDocument()

  expect(screen.getByRole('link', { name: 'Attendees CSV' })).toHaveAttribute(
    'href',
    '/api/organiser/events/ev1/exports/attendees.csv',
  )
  expect(screen.getByRole('link', { name: 'Orders CSV' })).toHaveAttribute(
    'href',
    '/api/organiser/events/ev1/exports/orders.csv',
  )

  await userEvent.type(screen.getByRole('searchbox', { name: 'Search' }), 'asha')
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'used')
  await waitFor(() =>
    expect(
      api.mock.calls.some(([url]) => {
        const u = new URL(String(url), 'http://x')
        return u.searchParams.get('q') === 'asha' && u.searchParams.get('status') === 'used'
      }),
    ).toBe(true),
  )
})

test('on a phone, attendees are cards with the same actions, search and no table', async () => {
  stubPhone()
  const api = mockApi({
    'GET /api/auth/me': ME,
    'GET /api/organiser/events/ev1/dashboard': { status: 200, body: DASH },
    'GET /api/organiser/events/ev1/attendees': {
      status: 200,
      body: { items: [ROW], total: 1, page: 1, per_page: 50 },
    },
  })
  renderRoute('/organiser/events/ev1/attendees')

  const list = await screen.findByRole('list', { name: 'Attendees, one card per ticket' })
  const card = within(list).getByRole('listitem')
  expect(card).toHaveTextContent(/^Asha Rao/) // who first, then status, then values
  expect(card).toHaveTextContent('asha@example.com')
  expect(card).toHaveTextContent('Checked in')
  expect(card).toHaveTextContent('TicketXJWJ-GC8C')
  expect(card).toHaveTextContent('TierFront row')
  expect(within(card).getByRole('button', { name: 'Refund order 3F9A1C2B' })).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  expect(screen.getAllByText('XJWJ-GC8C')).toHaveLength(1) // one copy only

  await userEvent.type(screen.getByRole('searchbox', { name: 'Search' }), 'asha')
  await waitFor(() =>
    expect(
      api.mock.calls.some(
        ([url]) => new URL(String(url), 'http://x').searchParams.get('q') === 'asha',
      ),
    ).toBe(true),
  )
})
