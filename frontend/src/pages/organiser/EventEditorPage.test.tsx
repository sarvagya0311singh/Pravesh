import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderRoute } from '@/test/renderRoute'

const ME = {
  status: 200,
  body: {
    id: 'u1',
    email: 'o@example.com',
    name: 'O',
    role: 'organiser',
    organiser_name: 'Live Co',
    email_verified: true,
    has_password: true,
  },
}

const EVENT = {
  id: 'ev1',
  slug: 'monsoon-gig',
  title: 'Monsoon Gig',
  category: 'concert',
  city: 'Mumbai',
  timezone: 'Asia/Kolkata',
  starts_at: '2027-01-20T14:00:00Z',
  starts_at_local: '2027-01-20T19:30:00',
  ends_at: '2027-01-20T17:00:00Z',
  ends_at_local: '2027-01-20T22:30:00',
  capacity: 100,
  status: 'published',
  tier_count: 0,
  total_quantity: 0,
  organiser_id: 'u1',
  description: '',
  venue_name: 'Neem Tree Courtyard',
  venue_address: '22 Filter Coffee Lane',
  cover_url: null,
  published_at: '2026-12-01T10:00:00Z',
  cancelled_at: null,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
  tiers: [],
  promo_codes: [],
}

const BASE = {
  'GET /api/auth/me': ME,
  'GET /api/organiser/events/ev1': { status: 200, body: EVENT },
  'GET /api/organiser/events/ev1/staff': { status: 200, body: { staff: [], invites: [] } },
}

afterEach(() => vi.unstubAllGlobals())

function patched(api: ReturnType<typeof mockApi>) {
  return api.mock.calls.some(([, init]) => init?.method === 'PATCH')
}

test('a preview that fails for a server reason saves nothing and can be retried', async () => {
  let previews = 0
  const api = mockApi({
    ...BASE,
    'POST /api/organiser/events/ev1/change-preview': () => {
      previews += 1
      return previews === 1
        ? { status: 503, body: { detail: 'Service unavailable.' } }
        : { status: 200, body: { changes: [], recipients: 0 } }
    },
    'PATCH /api/organiser/events/ev1': { status: 200, body: EVENT },
  })
  const user = userEvent.setup()
  renderRoute('/organiser/events/ev1')

  await user.click(await screen.findByRole('button', { name: 'Save details' }))
  expect(await screen.findByText(/couldn’t check who would be emailed/)).toBeInTheDocument()
  expect(patched(api)).toBe(false)

  await user.click(screen.getByRole('button', { name: 'Save details' }))
  await vi.waitFor(() => expect(patched(api)).toBe(true))
})

test('a validation error from the preview goes on to the save, so it shows by its field', async () => {
  const invalid = {
    status: 422,
    body: {
      detail: [
        { loc: ['body', 'starts_at_local'], msg: 'Choose a start time in the future.', type: 'x' },
      ],
    },
  }
  const api = mockApi({
    ...BASE,
    'POST /api/organiser/events/ev1/change-preview': invalid,
    'PATCH /api/organiser/events/ev1': invalid,
  })
  const user = userEvent.setup()
  renderRoute('/organiser/events/ev1')

  await user.click(await screen.findByRole('button', { name: 'Save details' }))
  expect(await screen.findByText('Choose a start time in the future.')).toBeInTheDocument()
  expect(patched(api)).toBe(true)
})
