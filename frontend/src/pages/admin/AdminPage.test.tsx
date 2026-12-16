import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderRoute } from '@/test/renderRoute'

afterEach(() => vi.unstubAllGlobals())

const user = (role: string) => ({
  status: 200,
  body: {
    id: 'me',
    email: 'me@example.com',
    name: 'Me',
    role,
    organiser_name: null,
    email_verified: true,
    has_password: true,
  },
})

test('admins suspend users after confirming, and see what needs attention', async () => {
  let active = true
  const api = mockApi({
    'GET /api/auth/me': user('admin'),
    'GET /api/admin/users': () => ({
      status: 200,
      body: {
        items: [
          {
            id: 'me',
            name: 'Me',
            email: 'me@example.com',
            role: 'admin',
            is_active: true,
            created_at: '2026-12-01T00:00:00Z',
          },
          {
            id: 'u2',
            name: 'Meera Iyer',
            email: 'meera@example.com',
            role: 'buyer',
            is_active: active,
            created_at: '2026-12-02T00:00:00Z',
          },
        ],
      },
    }),
    'POST /api/admin/users/u2/suspend': () => {
      active = false
      return {
        status: 200,
        body: {
          id: 'u2',
          name: 'Meera Iyer',
          email: 'meera@example.com',
          role: 'buyer',
          is_active: false,
          created_at: '2026-12-02T00:00:00Z',
        },
      }
    },
    'GET /api/admin/events': { status: 200, body: { items: [] } },
    'GET /api/admin/attention': {
      status: 200,
      body: {
        payment_reviews: [
          {
            payment_id: 'p1',
            razorpay_payment_id: 'pay_ABC',
            order_id: 'o1',
            order_ref: '3F9A1C2B',
            event_id: 'ev1',
            event_title: 'Stand-up Night',
            amount_paise: 100,
            currency: 'INR',
            review_note: 'amount 100 paise instead of the order total 49900',
            created_at: '2026-12-10T00:00:00Z',
          },
        ],
        failed_refunds: [],
        failed_emails: [],
      },
    },
  })
  renderRoute('/admin')

  const attention = await screen.findByRole('region', { name: 'Needs attention' })
  expect(await within(attention).findByText(/instead of the order total/)).toBeInTheDocument()

  const users = screen.getByRole('region', { name: 'Users' })
  const me = (await within(users).findByText('me@example.com')).closest('tr')!
  expect(within(me).queryByRole('button', { name: /Suspend/ })).not.toBeInTheDocument()

  await userEvent.click(within(users).getByRole('button', { name: 'Suspend meera@example.com' }))
  await userEvent.click(screen.getByRole('button', { name: 'Suspend' }))
  await waitFor(() =>
    expect(
      api.mock.calls.some(
        ([url, init]) => String(url).endsWith('/u2/suspend') && init?.method === 'POST',
      ),
    ).toBe(true),
  )
  expect(await within(users).findByText('Suspended')).toBeInTheDocument()
  expect(
    within(users).getByRole('button', { name: 'Reactivate meera@example.com' }),
  ).toBeInTheDocument()
})

test('organisers are told the admin page is not for them', async () => {
  mockApi({ 'GET /api/auth/me': user('organiser') })
  renderRoute('/admin')
  expect(await screen.findByText('This page is for admins')).toBeInTheDocument()
})
