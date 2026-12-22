import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { EventDetail } from '@/lib/events'
import { mockApi } from '@/test/renderRoute'

import { TierForm } from './TiersSection'

const EVENT: EventDetail = {
  id: 'ev1',
  slug: 'stand-up-night-abc123',
  title: 'Stand-up Night',
  category: 'comedy',
  city: 'Mumbai',
  timezone: 'Asia/Kolkata',
  starts_at: '2027-12-20T14:30:00Z',
  starts_at_local: '2027-12-20T20:00:00',
  ends_at: '2027-12-20T17:30:00Z',
  ends_at_local: '2027-12-20T23:00:00',
  capacity: 100,
  status: 'draft',
  tier_count: 1,
  total_quantity: 70,
  organiser_id: 'u1',
  description: '',
  venue_name: 'The Chuckle Cellar',
  venue_address: '',
  cover_url: null,
  published_at: null,
  cancelled_at: null,
  created_at: '2026-12-16T10:00:00Z',
  updated_at: '2026-12-16T10:00:00Z',
  tiers: [
    {
      id: 't1',
      name: 'General',
      description: '',
      price_paise: 49900,
      quantity: 70,
      sale_starts_at: null,
      sale_ends_at: null,
      sale_starts_at_local: null,
      sale_ends_at_local: null,
      sort_order: 0,
    },
  ],
  promo_codes: [],
}

function renderForm(onDone = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <TierForm event={EVENT} onDone={onDone} />
    </QueryClientProvider>,
  )
  return onDone
}

afterEach(() => vi.unstubAllGlobals())

test('checks the quantity against the remaining capacity while typing', async () => {
  const fetch = mockApi({})
  const user = userEvent.setup()
  renderForm()

  expect(screen.getByText('30 left within capacity')).toBeInTheDocument()
  await user.type(screen.getByLabelText('Quantity'), '31')
  expect(screen.getByText('Only 30 tickets left within the capacity of 100.')).toBeInTheDocument()
  expect(screen.getByLabelText('Quantity')).toHaveAttribute('aria-invalid', 'true')
  expect(screen.getByRole('button', { name: 'Add tier' })).toBeDisabled()

  await user.clear(screen.getByLabelText('Quantity'))
  await user.type(screen.getByLabelText('Quantity'), '30')
  expect(screen.queryByText(/tickets left within the capacity/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add tier' })).toBeEnabled()
  expect(fetch).not.toHaveBeenCalled()
})

test('sends the price in paise', async () => {
  const fetch = mockApi({ 'POST /api/organiser/events/ev1/tiers': { status: 201, body: EVENT } })
  const user = userEvent.setup()
  const onDone = renderForm()

  await user.type(screen.getByLabelText('Tier name'), 'VIP')
  await user.type(screen.getByLabelText('Price (₹)'), '1,999.5')
  expect(screen.getByText('₹1,999.50')).toBeInTheDocument() // live preview
  await user.type(screen.getByLabelText('Quantity'), '20')
  await user.click(screen.getByRole('button', { name: 'Add tier' }))

  const [, init] = fetch.mock.calls[0]
  expect(JSON.parse(String(init?.body))).toEqual({
    name: 'VIP',
    description: '',
    price_paise: 199950,
    quantity: 20,
    sale_starts_at_local: null,
    sale_ends_at_local: null,
  })
  await vi.waitFor(() => expect(onDone).toHaveBeenCalled())
})

test('refuses a price below ₹1 or one that is not a number', async () => {
  const fetch = mockApi({})
  const user = userEvent.setup()
  renderForm()
  await user.type(screen.getByLabelText('Tier name'), 'Cheap')
  await user.type(screen.getByLabelText('Quantity'), '5')

  await user.type(screen.getByLabelText('Price (₹)'), '0.50')
  await user.click(screen.getByRole('button', { name: 'Add tier' }))
  expect(screen.getByText('The lowest price is ₹1.')).toBeInTheDocument()

  await user.clear(screen.getByLabelText('Price (₹)'))
  await user.type(screen.getByLabelText('Price (₹)'), 'free')
  expect(screen.getByText('Enter a price in rupees, like 499 or 499.50.')).toBeInTheDocument()
  expect(fetch).not.toHaveBeenCalled()
})
