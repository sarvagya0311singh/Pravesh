import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderRoute } from '@/test/renderRoute'

const ME = {
  status: 200,
  body: {
    id: 'u1',
    email: 'b@example.com',
    name: 'B',
    role: 'buyer',
    organiser_name: null,
    email_verified: true,
    has_password: true,
  },
}

const EVENT = {
  slug: 'monsoon-gig',
  title: 'Monsoon Gig',
  status: 'published',
  starts_at: '2026-12-20T14:00:00Z',
  ends_at: '2026-12-20T17:00:00Z',
  starts_at_local: '2026-12-20T19:30:00',
  timezone: 'Asia/Kolkata',
  venue_name: 'Neem Tree Courtyard',
  venue_address: '22 Filter Coffee Lane',
  city: 'Mumbai',
  is_past: false,
}

function ticket(over: Record<string, unknown> = {}) {
  return {
    id: 't1',
    code: '7K3M-QX9P',
    tier_name: 'Front row',
    status: 'valid',
    void_reason: null,
    order_id: 'o1',
    issued_at: '2026-12-16T10:00:00Z',
    checked_in_at: null,
    voided_at: null,
    qr: 'PV1.AQEBkJ5x0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000',
    event: EVENT,
    ...over,
  }
}

afterEach(() => vi.unstubAllGlobals())

test('a ticket shows a large QR, its code, the event and how to scan it', async () => {
  mockApi({ 'GET /api/auth/me': ME, 'GET /api/me/tickets/t1': { status: 200, body: ticket() } })
  renderRoute('/tickets/t1')

  const qr = await screen.findByRole('img', { name: 'QR code for ticket 7K3M-QX9P' })
  expect(qr.tagName.toLowerCase()).toBe('svg')
  expect(qr.querySelector('path')?.getAttribute('d')).toMatch(/^M\d+ \d+h1v1h-1z/)
  expect(screen.getByRole('heading', { name: 'Monsoon Gig' })).toBeInTheDocument()
  expect(screen.getByText('Sun, 20 Dec 2026 · 7:30 PM IST')).toBeInTheDocument()
  expect(screen.getByText('7K3M-QX9P')).toBeInTheDocument()
  expect(screen.getByText('Valid')).toBeInTheDocument()
  expect(screen.getByText(/Turn your screen brightness up/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'My tickets' })).toHaveAttribute('href', '/tickets')
})

test('a void ticket says why and shows no QR', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/me/tickets/t1': {
      status: 200,
      body: ticket({
        status: 'void',
        void_reason: 'event_cancelled',
        qr: null,
        event: { ...EVENT, status: 'cancelled' },
      }),
    },
  })
  renderRoute('/tickets/t1')

  await screen.findByText('This ticket isn’t valid')
  const state = screen.getByRole('status')
  expect(within(state).getByText('The event was cancelled.')).toBeInTheDocument()
  expect(screen.getByText('Not valid')).toBeInTheDocument()
  expect(screen.queryByRole('img', { name: /QR code/ })).not.toBeInTheDocument()
  expect(screen.queryByText(/screen brightness/)).not.toBeInTheDocument()
})

test("someone else's ticket is not found", async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/me/tickets/t9': { status: 404, body: { detail: 'Ticket not found.' } },
  })
  renderRoute('/tickets/t9')
  expect(
    await screen.findByRole('heading', { name: 'We couldn’t find this ticket' }),
  ).toBeInTheDocument()
})

test('my tickets lists events as stubs, upcoming first, with each ticket linked', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/me/tickets': {
      status: 200,
      body: {
        events: [
          {
            event: EVENT,
            tickets: [
              {
                id: 't1',
                code: '7K3M-QX9P',
                tier_name: 'Front row',
                status: 'valid',
                void_reason: null,
              },
              {
                id: 't2',
                code: '2D8F-HN4T',
                tier_name: 'Front row',
                status: 'valid',
                void_reason: null,
              },
            ],
          },
          {
            event: { ...EVENT, slug: 'old', title: 'Last Year Live', is_past: true },
            tickets: [
              {
                id: 't3',
                code: 'AAAA-BBBB',
                tier_name: 'General',
                status: 'used',
                void_reason: null,
              },
            ],
          },
        ],
      },
    },
  })
  renderRoute('/tickets')

  expect(await screen.findByRole('heading', { name: 'Monsoon Gig' })).toBeInTheDocument()
  const upcoming = screen.getByRole('list', { name: '2 tickets for Monsoon Gig' })
  const links = within(upcoming).getAllByRole('link')
  expect(links.map((a) => a.getAttribute('href'))).toEqual(['/tickets/t1', '/tickets/t2'])
  const past = screen.getByRole('region', { name: 'Past events' })
  expect(within(past).getByText('Last Year Live')).toBeInTheDocument()
  expect(within(past).getByText('Checked in')).toBeInTheDocument()
  const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
  expect(headings.indexOf('Monsoon Gig')).toBeLessThan(headings.indexOf('Last Year Live'))
})

test('my tickets with nothing booked points to what’s on', async () => {
  mockApi({ 'GET /api/auth/me': ME, 'GET /api/me/tickets': { status: 200, body: { events: [] } } })
  renderRoute('/tickets')
  expect(await screen.findByText('No tickets yet')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See what’s on' })).toHaveAttribute('href', '/')
})

test('a valid upcoming ticket offers the calendar file and a resend', async () => {
  const api = mockApi({
    'GET /api/auth/me': ME,
    'GET /api/me/tickets/t1': { status: 200, body: ticket() },
    'POST /api/me/orders/o1/email-tickets': {
      status: 202,
      body: { message: "We've sent your tickets to b@example.com again." },
    },
  })
  const user = userEvent.setup()
  renderRoute('/tickets/t1')

  const calendar = await screen.findByRole('link', { name: 'Add to calendar' })
  expect(calendar).toHaveAttribute('href', '/api/me/tickets/t1/calendar.ics')
  expect(calendar).toHaveAttribute('download')

  await user.click(screen.getByRole('button', { name: 'Email my tickets again' }))
  expect(await screen.findByText(/sent your tickets to b@example.com again/)).toBeInTheDocument()
  expect(
    api.mock.calls.some(([url]) => String(url).endsWith('/api/me/orders/o1/email-tickets')),
  ).toBe(true)
})

test('the resend limit is explained', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/me/tickets/t1': { status: 200, body: ticket() },
    'POST /api/me/orders/o1/email-tickets': {
      status: 429,
      body: { detail: "We've sent these tickets a few times already. Try again in 40 minutes." },
    },
  })
  const user = userEvent.setup()
  renderRoute('/tickets/t1')

  await user.click(await screen.findByRole('button', { name: 'Email my tickets again' }))
  expect(await screen.findByText(/Try again in 40 minutes/)).toBeInTheDocument()
})

test.each([
  ['a past event', ticket({ event: { ...EVENT, is_past: true } })],
  ['a used ticket', ticket({ status: 'used', checked_in_at: '2026-12-20T14:10:00Z' })],
])('no calendar file or resend for %s', async (_, body) => {
  mockApi({ 'GET /api/auth/me': ME, 'GET /api/me/tickets/t1': { status: 200, body } })
  renderRoute('/tickets/t1')
  await screen.findByRole('heading', { name: 'Monsoon Gig' })
  expect(screen.queryByRole('link', { name: 'Add to calendar' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Email my tickets again' })).not.toBeInTheDocument()
})

test('the ticket QR page never shows the demo notice', async () => {
  mockApi({
    'GET /api/site': { status: 200, body: { demo_mode: true } },
    'GET /api/auth/me': ME,
    'GET /api/me/tickets/t1': { status: 200, body: ticket() },
  })
  renderRoute('/tickets/t1')
  await screen.findByRole('img', { name: 'QR code for ticket 7K3M-QX9P' })
  expect(screen.queryByText(/Demo site/)).not.toBeInTheDocument()
})
