import { screen, waitFor } from '@testing-library/react'

import { WAKE_MESSAGE } from '@/components/feedback/WakeNotice'
import type { PublicEvent, PublicTier } from '@/lib/catalogue'
import { ApiError, ApiUnreachableError, apiFetch } from '@/lib/api'
import { createQueryClient } from '@/lib/queryClient'
import { setWakeTiming } from '@/lib/wake'
import { renderRoute } from '@/test/renderRoute'

// The scanner's camera is replaced (jsdom has none).
vi.mock('@/hooks/useQrCamera', () => ({
  useQrCamera: () => ({
    videoRef: { current: null },
    state: 'running',
    torchSupported: false,
    torchOn: false,
    toggleTorch: () => {},
  }),
}))

// --- A stand-in for the sleeping Render service ---------------------------------------
// The first request hangs, then gets a proxy's 502 page; the next gets Render's HTML
// "loading" page with a 200; after that the API answers normally.

type Reply = { status: number; body: unknown }

const HTML = { 'Content-Type': 'text/html; charset=utf-8' }

function sleepyServer(handlers: Record<string, Reply>, { slowMs = 120 } = {}) {
  let served = 0
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    const key = `${init?.method ?? 'GET'} ${url.pathname}`
    served += 1
    if (served === 1) {
      await new Promise((resolve) => setTimeout(resolve, slowMs))
      return new Response('<html><body>502 Bad Gateway</body></html>', {
        status: 502,
        headers: HTML,
      })
    }
    if (served === 2) {
      return new Response('<!doctype html><title>Service waking up</title>', {
        status: 200,
        headers: HTML,
      })
    }
    const handler = handlers[key]
    if (!handler) throw new TypeError(`Unexpected request: ${key}`)
    return new Response(JSON.stringify(handler.body), {
      status: handler.status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

const announcer = () => screen.getByTestId('wake-announcer')

beforeEach(() => {
  // Short, but in the same order as the real 3 s notice, 1-5 s waits and 3 min limit.
  setWakeTiming({ noticeAfterMs: 50, retryDelaysMs: [30], giveUpAfterMs: 5000 })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  sessionStorage.clear()
})

/** The notice appears, is announced, then gives way to the page. */
async function expectWakeThenPage(findPage: () => Promise<HTMLElement>) {
  expect(await screen.findByTestId('wake-notice')).toBeInTheDocument()
  expect(announcer()).toHaveTextContent(WAKE_MESSAGE)
  expect(await findPage()).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByTestId('wake-notice')).not.toBeInTheDocument())
  expect(announcer()).toHaveTextContent('')
}

// --- Fixtures -----------------------------------------------------------------------

const LOGGED_OUT = { status: 401, body: { detail: 'You need to log in.' } }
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

function tier(id: string, name: string, price: number): PublicTier {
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
    remaining: 50,
    low_stock: false,
  }
}

const EVENT: PublicEvent = {
  slug: 'gig',
  title: 'Monsoon Gig',
  category: 'concert',
  description: '',
  venue_name: 'Neem Tree Courtyard',
  venue_address: '',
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
  tiers: [tier('t-gen', 'General', 49900)],
}

// --- Direct links -------------------------------------------------------------------

test('an event link opened while the server sleeps shows the notice, then the event', async () => {
  const fetch = sleepyServer({
    'GET /api/auth/me': LOGGED_OUT,
    'GET /api/auth/providers': { status: 200, body: { google: false } },
    'GET /api/events/gig': { status: 200, body: EVENT },
  })
  renderRoute('/e/gig', createQueryClient())
  await expectWakeThenPage(() => screen.findByRole('heading', { level: 1, name: 'Monsoon Gig' }))
  // The HTML page was never taken for data: the event request was simply tried again.
  expect(fetch.mock.calls.length).toBeGreaterThanOrEqual(4)
})

test('a ticket link works the same way', async () => {
  sleepyServer({
    'GET /api/auth/me': ME,
    'GET /api/me/tickets/t1': {
      status: 200,
      body: {
        id: 't1',
        code: '7K3M-QX9P',
        tier_name: 'Front row',
        status: 'valid',
        void_reason: null,
        order_id: 'o1',
        issued_at: '2026-12-16T10:00:00Z',
        checked_in_at: null,
        voided_at: null,
        qr: 'PV1.AQEBkJ5x00000000000000000000000000000000000000000000000000000000000000',
        event: {
          slug: 'gig',
          title: 'Monsoon Gig',
          status: 'published',
          starts_at: '2027-12-19T14:30:00Z',
          ends_at: '2027-12-19T16:30:00Z',
          starts_at_local: '2027-12-19T20:00:00',
          timezone: 'Asia/Kolkata',
          venue_name: 'Neem Tree Courtyard',
          venue_address: '',
          city: 'Mumbai',
          is_past: false,
        },
      },
    },
  })
  renderRoute('/tickets/t1', createQueryClient())
  await expectWakeThenPage(() => screen.findByRole('img', { name: 'QR code for ticket 7K3M-QX9P' }))
})

test('a checkout link works the same way', async () => {
  sleepyServer({
    'GET /api/auth/me': ME,
    'GET /api/events/gig': { status: 200, body: EVENT },
    'POST /api/checkout/quote': {
      status: 200,
      body: {
        items: [
          {
            tier_id: 't-gen',
            tier_name: 'General',
            quantity: 2,
            unit_price_paise: 49900,
            line_total_paise: 99800,
          },
        ],
        ticket_count: 2,
        subtotal_paise: 99800,
        discount_paise: 0,
        total_paise: 99800,
        promo_code: null,
        currency: 'INR',
      },
    },
  })
  renderRoute('/checkout?event=gig&t=t-gen:2', createQueryClient())
  await expectWakeThenPage(() => screen.findByText('Total for 2 tickets'))
})

test('a scanner link works the same way', async () => {
  sleepyServer({
    'GET /api/auth/me': ME,
    'GET /api/checkin/e1': {
      status: 200,
      body: {
        id: 'e1',
        title: 'Monsoon Gig',
        status: 'published',
        starts_at: '2026-12-20T14:00:00Z',
        ends_at: '2026-12-20T17:00:00Z',
        timezone: 'Asia/Kolkata',
        venue_name: 'Neem Tree Courtyard',
        city: 'Mumbai',
        role: 'staff',
        can_undo: false,
        opens_at: '2026-12-20T02:00:00Z',
        closes_at: '2099-12-20T23:00:00Z',
        is_open: true,
      },
    },
    'GET /api/checkin/e1/stats': {
      status: 200,
      body: { checked_in: 3, total: 45, tiers: [], recent: [] },
    },
    'GET /api/tickets/public-keys': { status: 200, body: { keys: [] } },
  })
  renderRoute('/scan/e1', createQueryClient())
  await expectWakeThenPage(() => screen.findByText('Monsoon Gig'))
})

// --- What is and isn't retried --------------------------------------------------------

test('a server that never wakes ends in the normal error with Try again', async () => {
  setWakeTiming({ noticeAfterMs: 50, retryDelaysMs: [30], giveUpAfterMs: 400 })
  let awake = false
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const path = new URL(String(input), 'http://localhost').pathname
      if (!awake) return new Response('<html>Bad gateway</html>', { status: 502, headers: HTML })
      const bodies: Record<string, unknown> = {
        '/api/auth/me': LOGGED_OUT.body,
        '/api/auth/providers': { google: false },
        '/api/events/gig': EVENT,
      }
      return new Response(JSON.stringify(bodies[path]), {
        status: path === '/api/auth/me' ? 401 : 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  renderRoute('/e/gig', createQueryClient())
  expect(await screen.findByTestId('wake-notice')).toBeInTheDocument()
  const retry = await screen.findByRole('button', { name: 'Try again' })
  expect(screen.queryByTestId('wake-notice')).not.toBeInTheDocument()

  awake = true
  retry.click()
  expect(await screen.findByRole('heading', { level: 1, name: 'Monsoon Gig' })).toBeInTheDocument()
})

test('a real API error is not retried and shows at once', async () => {
  const fetch = vi.fn(
    async () =>
      new Response(JSON.stringify({ detail: 'Event not found.' }), {
        status: 404,
        headers: { 'Content-Type': 'application/json' },
      }),
  )
  vi.stubGlobal('fetch', fetch)
  await expect(apiFetch('/api/events/nope')).rejects.toBeInstanceOf(ApiError)
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('a POST is never retried, even while the server wakes', async () => {
  const fetch = vi.fn(
    async () => new Response('<html>Bad gateway</html>', { status: 502, headers: HTML }),
  )
  vi.stubGlobal('fetch', fetch)
  await expect(apiFetch('/api/checkout/holds', { method: 'POST', body: {} })).rejects.toEqual(
    new ApiUnreachableError(),
  )
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('a successful answer that is not JSON counts as unreachable, never as data', async () => {
  setWakeTiming({ giveUpAfterMs: 0 })
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async () => new Response('<!doctype html><p>Loading</p>', { status: 200, headers: HTML }),
    ),
  )
  await expect(apiFetch('/api/events')).rejects.toBeInstanceOf(ApiUnreachableError)
})

test('an offline browser fails at once instead of waiting for a server', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  const fetch = vi.fn(async () => {
    throw new TypeError('Failed to fetch')
  })
  vi.stubGlobal('fetch', fetch)
  await expect(apiFetch('/api/events')).rejects.toBeInstanceOf(ApiUnreachableError)
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('a cancelled request stops retrying', async () => {
  const fetch = vi.fn(
    async () => new Response('<html>Bad gateway</html>', { status: 502, headers: HTML }),
  )
  vi.stubGlobal('fetch', fetch)
  const controller = new AbortController()
  const pending = apiFetch('/api/events', { signal: controller.signal })
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
  controller.abort()
  await expect(pending).rejects.toBeDefined()
  const calls = fetch.mock.calls.length
  await new Promise((resolve) => setTimeout(resolve, 100))
  expect(fetch).toHaveBeenCalledTimes(calls)
})

test('a quick answer never shows the notice', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async () =>
        new Response(JSON.stringify({ items: [] }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
    ),
  )
  renderRoute('/login', createQueryClient())
  await new Promise((resolve) => setTimeout(resolve, 120))
  expect(screen.queryByTestId('wake-notice')).not.toBeInTheDocument()
})
