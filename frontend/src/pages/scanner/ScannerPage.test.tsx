import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderRoute } from '@/test/renderRoute'

// The camera is replaced by a fake that hands the page whatever QR text a test "shows" it.
const camera = vi.hoisted(() => ({ read: (() => {}) as (text: string) => void }))
vi.mock('@/hooks/useQrCamera', () => ({
  useQrCamera: ({ onRead }: { onRead: (text: string) => void }) => {
    camera.read = onRead
    return {
      videoRef: { current: null },
      state: 'running',
      torchSupported: false,
      torchOn: false,
      toggleTorch: () => {},
    }
  },
}))

const ME = {
  status: 200,
  body: {
    id: 'u1',
    email: 'door@example.com',
    name: 'Ravi',
    role: 'buyer',
    organiser_name: null,
    email_verified: true,
    has_password: true,
  },
}

const EVENT = {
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
  closes_at: '2026-12-20T23:00:00Z',
  is_open: true,
}

const STATS = { checked_in: 312, total: 450, tiers: [], recent: [] }

const VALID = {
  result: 'valid',
  ticket: { id: 't1', code: '7K3M-QX9P', tier_name: 'Front row' },
  first_name: 'Asha',
  checked_in_at: null,
  checked_in_by: null,
  void_reason: null,
}

const USED = {
  result: 'already_used',
  ticket: { id: 't1', code: '7K3M-QX9P', tier_name: 'Front row' },
  first_name: null,
  checked_in_at: '2026-12-20T14:12:00Z',
  checked_in_by: 'Ravi',
  void_reason: null,
}

type Reply = { status: number; body: unknown }

function api(scan: Reply | ((init?: RequestInit) => Reply), event: object = EVENT) {
  return mockApi({
    'GET /api/auth/me': ME,
    'GET /api/checkin/e1': { status: 200, body: event },
    'GET /api/checkin/e1/stats': { status: 200, body: STATS },
    'GET /api/tickets/public-keys': { status: 200, body: { keys: [] } },
    'POST /api/checkin/e1/scan': scan,
  })
}

const scans = (fetchMock: ReturnType<typeof mockApi>) =>
  fetchMock.mock.calls
    .filter(([url, init]) => String(url).endsWith('/scan') && init?.method === 'POST')
    .map(([, init]) => JSON.parse(String(init?.body)))

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

async function openScanner() {
  renderRoute('/scan/e1')
  expect(await screen.findByRole('heading', { name: 'Monsoon Gig' })).toBeInTheDocument()
}

test('the top bar shows the live checked-in count', async () => {
  api({ status: 200, body: VALID })
  await openScanner()
  expect(await screen.findByText('312 / 450')).toBeInTheDocument()
  expect(screen.getByText(/checked in/)).toBeInTheDocument()
})

test('a valid ticket fills the screen in green and clears itself after 3 seconds', async () => {
  api({ status: 200, body: VALID })
  await openScanner()

  await act(async () => camera.read('PV1.ticket-one'))

  const screenEl = (await screen.findByText('Valid')).closest('[data-result]') as HTMLElement
  expect(screenEl).toHaveAttribute('data-result', 'valid')
  expect(screenEl).toHaveAttribute('role', 'status')
  expect(within(screenEl).getByText('Asha')).toBeInTheDocument()
  expect(within(screenEl).getByText('Front row')).toBeInTheDocument()
  expect(within(screenEl).getByText('7K3M-QX9P')).toBeInTheDocument()

  await act(async () => vi.advanceTimersByTime(2900))
  expect(screen.getByText('Valid')).toBeInTheDocument()
  await act(async () => vi.advanceTimersByTime(200))
  expect(screen.queryByText('Valid')).not.toBeInTheDocument()
})

test('a red result stays until it is tapped, with when and by whom', async () => {
  api({ status: 200, body: USED })
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  await openScanner()

  await act(async () => camera.read('PV1.ticket-one'))

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveAttribute('data-result', 'already_used')
  expect(within(alert).getByText('Already used')).toBeInTheDocument()
  expect(within(alert).getByText('Checked in at 7:42 PM IST by Ravi')).toBeInTheDocument()
  expect(within(alert).queryByRole('button', { name: 'Undo check-in' })).not.toBeInTheDocument()

  await act(async () => vi.advanceTimersByTime(10_000))
  expect(screen.getByRole('alert')).toBeInTheDocument()
  await user.click(within(alert).getByText('Already used'))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test.each([
  [{ result: 'void', void_reason: 'refunded' }, 'Refunded'],
  [{ result: 'void', void_reason: 'event_cancelled' }, 'Event cancelled'],
  [{ result: 'wrong_event' }, 'Different event'],
  [{ result: 'invalid' }, 'Not a Pravesh ticket, or the code is wrong'],
])('a %j scan says "Not a valid ticket" and why', async (over, reason) => {
  api({ status: 200, body: { ...USED, ticket: null, checked_in_at: null, ...over } })
  await openScanner()
  await act(async () => camera.read('PV1.whatever'))
  const alert = await screen.findByRole('alert')
  expect(within(alert).getByText('Not a valid ticket')).toBeInTheDocument()
  expect(within(alert).getByText(reason)).toBeInTheDocument()
})

test('the same QR is ignored for 3 seconds after its result; another ticket is not', async () => {
  const fetchMock = api({ status: 200, body: VALID })
  await openScanner()

  await act(async () => camera.read('PV1.ticket-one'))
  await screen.findByText('Valid')
  await act(async () => camera.read('PV1.ticket-two')) // a result is showing: ignored
  await act(async () => vi.advanceTimersByTime(3100)) // valid clears itself
  expect(screen.queryByText('Valid')).not.toBeInTheDocument()

  await act(async () => camera.read('PV1.ticket-one')) // still in front of the camera
  expect(scans(fetchMock)).toEqual([{ token: 'PV1.ticket-one' }])

  await act(async () => camera.read('PV1.ticket-two'))
  await screen.findByText('Valid')
  expect(scans(fetchMock)).toEqual([{ token: 'PV1.ticket-one' }, { token: 'PV1.ticket-two' }])
  await act(async () => vi.advanceTimersByTime(3100))

  await act(async () => vi.advanceTimersByTime(3100))
  await act(async () => camera.read('PV1.ticket-one')) // long after: scanned again
  await screen.findByText('Valid')
  expect(scans(fetchMock)).toHaveLength(3)
})

test('typing a code formats it as XXXX-XXXX and checks it in', async () => {
  const fetchMock = api({ status: 200, body: VALID })
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  await openScanner()

  await user.click(screen.getByRole('button', { name: 'Type code' }))
  const input = screen.getByLabelText('Ticket code')
  const submit = screen.getByRole('button', { name: 'Check in' })
  await user.type(input, '7k3m')
  expect(input).toHaveValue('7K3M')
  expect(submit).toBeDisabled()
  await user.type(input, 'qx9p')
  expect(input).toHaveValue('7K3M-QX9P')
  await user.click(submit)

  expect(await screen.findByText('Valid')).toBeInTheDocument()
  expect(scans(fetchMock)).toEqual([{ code: '7K3M-QX9P' }])
  expect(input).toHaveValue('')
})

test('offline, the scanner says scans can’t be checked and sends nothing', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  const fetchMock = api({ status: 200, body: VALID })
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  await openScanner()

  expect(screen.getByRole('alert')).toHaveTextContent('No connection, scans can’t be checked')
  await act(async () => camera.read('PV1.ticket-one'))
  await user.click(screen.getByRole('button', { name: 'Type code' }))
  await user.type(screen.getByLabelText('Ticket code'), '7K3MQX9P')
  expect(screen.getByRole('button', { name: 'Check in' })).toBeDisabled()
  expect(scans(fetchMock)).toEqual([])
  expect(screen.queryByText('Valid')).not.toBeInTheDocument()
})

test('a lost connection mid-scan is never shown as a result', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/checkin/e1': { status: 200, body: EVENT },
    'GET /api/checkin/e1/stats': { status: 200, body: STATS },
    'GET /api/tickets/public-keys': { status: 200, body: { keys: [] } },
  })
  const fetchMock = vi.mocked(fetch)
  const original = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation((input, init) =>
    String(input).endsWith('/scan')
      ? Promise.reject(new TypeError('Failed to fetch'))
      : original(input, init),
  )
  await openScanner()
  await act(async () => camera.read('PV1.ticket-one'))
  const alert = await screen.findByRole('alert')
  expect(within(alert).getByText('Couldn’t check this ticket')).toBeInTheDocument()
  expect(alert).toHaveTextContent('No connection, scans can’t be checked')
  expect(screen.queryByText('Valid')).not.toBeInTheDocument()
})

test('the organiser can undo a check-in from the "Already used" screen', async () => {
  const fetchMock = api(
    { status: 200, body: USED },
    { ...EVENT, role: 'organiser', can_undo: true },
  )
  mockUndo(fetchMock)
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  await openScanner()
  await act(async () => camera.read('PV1.ticket-one'))
  const alert = await screen.findByRole('alert')
  await user.click(within(alert).getByRole('button', { name: 'Undo check-in' }))
  expect(await within(alert).findByText('Check-in undone. Scan the ticket again.')).toBeVisible()
  expect(screen.getByRole('alert')).toBeInTheDocument() // the tap on Undo didn't dismiss it
})

function mockUndo(fetchMock: ReturnType<typeof mockApi>) {
  const original = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation((input, init) =>
    String(input).endsWith('/tickets/t1/undo')
      ? Promise.resolve(
          new Response(JSON.stringify({ ticket_id: 't1', status: 'valid' }), { status: 200 }),
        )
      : original(input, init),
  )
}

test('outside the scan window the scanner says when check-in opens', async () => {
  api({ status: 200, body: VALID }, { ...EVENT, is_open: false, opens_at: '2099-01-01T00:00:00Z' })
  renderRoute('/scan/e1')
  expect(await screen.findByRole('heading', { name: 'Check-in isn’t open' })).toBeInTheDocument()
  expect(screen.getByText(/Check-in opens Thu, 1 Jan 2099/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Type code' })).not.toBeInTheDocument()
})

test('someone who may not scan the event is told so', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/checkin/e1': { status: 404, body: { detail: 'Event not found.' } },
  })
  renderRoute('/scan/e1')
  expect(
    await screen.findByRole('heading', { name: 'You can’t scan this event' }),
  ).toBeInTheDocument()
})
