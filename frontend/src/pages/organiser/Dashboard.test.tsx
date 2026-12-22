import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { Dashboard } from '@/lib/dashboard'
import { mockApi, renderRoute } from '@/test/renderRoute'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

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

function dashboard(over: Partial<Dashboard> = {}): Dashboard {
  return {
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
        price_paise: 149900,
        quantity: 2000,
        sold: 1240,
        held: 12,
        remaining: 748,
      },
    ],
    totals: { quantity: 2000, sold: 1240, held: 12, remaining: 748 },
    money: {
      gross_paise: 185876000,
      refunded_paise: 299800,
      refunding_paise: 0,
      net_paise: 185576200,
    },
    orders_by_status: [
      { status: 'paid', orders: 610, tickets: 1240 },
      { status: 'refunded', orders: 1, tickets: 2 },
    ],
    sales_by_day: [
      { date: '2027-12-01', tickets: 400 },
      { date: '2027-12-02', tickets: 0 },
      { date: '2027-12-03', tickets: 840 },
    ],
    checkin: { checked_in: 0, total: 1240, tiers: [], recent: [] },
    recent_orders: [
      {
        id: 'o1',
        ref: '3F9A1C2B',
        status: 'paid',
        buyer_name: 'Asha Rao',
        tickets: 2,
        tiers: 'Front row × 2',
        total_paise: 299800,
        paid_at: '2027-12-03T10:00:00Z',
        refund_reason: null,
        refund_failed: false,
      },
    ],
    refunds: { pending: 0, refunded: 1, failed: [] },
    ...over,
  }
}

test('the dashboard shows server numbers with ₹ and Indian grouping', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/organiser/events/ev1/dashboard': { status: 200, body: dashboard() },
  })
  renderRoute('/organiser/events/ev1/dashboard')

  const money = await screen.findByRole('region', { name: 'Money' })
  expect(within(money).getByText('₹18,58,760')).toBeInTheDocument()
  expect(within(money).getByText('₹2,998')).toBeInTheDocument()
  expect(within(money).getByText('₹18,55,762')).toBeInTheDocument()
  const tickets = screen.getByRole('region', { name: 'Tickets' })
  expect(within(tickets).getByText('1,240')).toBeInTheDocument()
  expect(within(tickets).getByText('of 2,000')).toBeInTheDocument()
  expect(screen.getByRole('group', { name: /Tickets sold per day\. 3 days/ })).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Show as table' }))
  const table = screen.getByRole('table', { name: 'Tickets sold per day' })
  expect(within(table).getByRole('cell', { name: '840' })).toBeInTheDocument()
})

test('the refund dialog needs a reason and says what will happen', async () => {
  const api = mockApi({
    'GET /api/auth/me': ME,
    'GET /api/organiser/events/ev1/dashboard': { status: 200, body: dashboard() },
    'POST /api/organiser/events/ev1/orders/o1/refund': {
      status: 200,
      body: {
        order_id: 'o1',
        status: 'refund_pending',
        tickets_voided: 2,
        seats_returned: true,
        promo_returned: false,
      },
    },
  })
  renderRoute('/organiser/events/ev1/dashboard')

  await userEvent.click(await screen.findByRole('button', { name: 'Refund order 3F9A1C2B' }))
  const dialog = screen.getByRole('dialog', { name: 'Refund order 3F9A1C2B?' })
  expect(dialog).toHaveTextContent(
    "Its 2 tickets are voided now, so they can't be used at the door.",
  )
  expect(dialog).toHaveTextContent('The seats go back on sale.')
  expect(dialog).toHaveTextContent('The buyer is emailed')
  const confirm = within(dialog).getByRole('button', { name: 'Refund ₹2,998' })
  expect(confirm).toBeDisabled()

  const reason = within(dialog).getByLabelText('Reason (the buyer sees this)')
  await userEvent.type(reason, '   ')
  expect(confirm).toBeDisabled()
  fireEvent.blur(reason)
  expect(within(dialog).getByText('Add a reason before refunding.')).toBeInTheDocument()

  await userEvent.type(reason, 'Asked to cancel')
  expect(confirm).toBeEnabled()
  await userEvent.click(confirm)

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  const call = api.mock.calls.find(
    ([url, init]) => String(url).endsWith('/refund') && init?.method === 'POST',
  )!
  expect(JSON.parse(String(call[1]!.body))).toEqual({ reason: 'Asked to cancel' })
})

test('after the event starts, the dialog says the seats stay sold', async () => {
  const started = dashboard()
  started.event = { ...started.event, has_started: true, refund_returns_seats: false }
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/organiser/events/ev1/dashboard': { status: 200, body: started },
  })
  renderRoute('/organiser/events/ev1/dashboard')

  await userEvent.click(await screen.findByRole('button', { name: 'Refund order 3F9A1C2B' }))
  expect(screen.getByRole('dialog')).toHaveTextContent(
    "The event has started, so the seats don't go back on sale.",
  )
})

test('a failed refund shows a warning with a retry', async () => {
  const failed = dashboard({
    refunds: {
      pending: 1,
      refunded: 0,
      failed: [
        {
          order_id: 'o9',
          ref: 'AB12CD34',
          buyer_name: 'Ravi Kumar',
          amount_paise: 99900,
          failed_at: '2027-12-04T06:00:00Z',
          attempts: 0,
        },
      ],
    },
  })
  const api = mockApi({
    'GET /api/auth/me': ME,
    'GET /api/organiser/events/ev1/dashboard': { status: 200, body: failed },
    'POST /api/organiser/events/ev1/orders/o9/refund/retry': {
      status: 200,
      body: { order_id: 'o9', status: 'refund_pending' },
    },
  })
  renderRoute('/organiser/events/ev1/dashboard')

  const warning = await screen.findByRole('alert', { name: 'Failed refunds' })
  expect(warning).toHaveTextContent("A refund didn't go through")
  expect(warning).toHaveTextContent('Ravi Kumar')
  expect(warning).toHaveTextContent('₹999')
  await userEvent.click(
    within(warning).getByRole('button', { name: 'Retry refund for order AB12CD34' }),
  )
  await waitFor(() =>
    expect(
      api.mock.calls.some(
        ([url, init]) => String(url).endsWith('/o9/refund/retry') && init?.method === 'POST',
      ),
    ).toBe(true),
  )
})

test('check-in refreshes every 10 seconds', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  let checked = 0
  const api = mockApi({
    'GET /api/auth/me': ME,
    'GET /api/organiser/events/ev1/dashboard': { status: 200, body: dashboard() },
    'GET /api/checkin/ev1/stats': () => {
      checked += 5
      return { status: 200, body: { checked_in: checked, total: 1240, tiers: [], recent: [] } }
    },
  })
  renderRoute('/organiser/events/ev1/dashboard')
  const panel = await screen.findByRole('region', { name: 'Check-in' })
  expect(panel).toHaveTextContent('0 / 1,240 checked in')

  await act(() => vi.advanceTimersByTimeAsync(10_000))
  await waitFor(() => expect(panel).toHaveTextContent('5 / 1,240 checked in'))
  expect(api.mock.calls.filter(([url]) => String(url).includes('/stats'))).toHaveLength(1)
})
