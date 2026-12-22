import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { StaffSection } from '@/components/organiser/StaffSection'
import type { EventDetail } from '@/lib/events'
import { mockApi, renderRoute } from '@/test/renderRoute'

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

const STAFF_URL = '/api/organiser/events/e1/staff'
const EVENT = { id: 'e1', timezone: 'Asia/Kolkata', status: 'published' } as EventDetail

afterEach(() => vi.unstubAllGlobals())

function renderSection() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <StaffSection event={EVENT} />
    </QueryClientProvider>,
  )
}

test('the organiser invites door staff by email and sees who is pending', async () => {
  let invites: object[] = []
  const fetchMock = mockApi({
    [`GET ${STAFF_URL}`]: () => ({
      status: 200,
      body: {
        staff: [
          {
            user_id: 'u9',
            name: 'Meera',
            email: 'meera@example.com',
            added_at: '2026-12-16T10:00:00Z',
          },
        ],
        invites,
      },
    }),
    [`POST ${STAFF_URL}/invites`]: (init) => {
      const { email } = JSON.parse(String(init?.body)) as { email: string }
      const invite = {
        id: 'i1',
        email,
        created_at: '2026-12-16T10:00:00Z',
        expires_at: '2026-12-23T10:00:00Z',
        expired: false,
      }
      invites = [invite]
      return { status: 201, body: invite }
    },
  })
  const user = userEvent.setup()
  renderSection()

  const team = await screen.findByRole('list', { name: 'Check-in staff' })
  expect(within(team).getByText('Meera')).toBeInTheDocument()
  expect(within(team).getByRole('button', { name: 'Remove' })).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Send invite' }))
  expect(screen.getByText('Enter an email address.')).toBeInTheDocument()

  await user.type(screen.getByLabelText('Email address'), '  ravi@example.com ')
  await user.click(screen.getByRole('button', { name: 'Send invite' }))

  expect(await screen.findByText('Invite sent to ravi@example.com.')).toBeInTheDocument()
  expect(screen.getByLabelText('Email address')).toHaveValue('')
  const pending = await screen.findByRole('list', { name: 'Pending invites' })
  expect(within(pending).getByText('ravi@example.com')).toBeInTheDocument()
  expect(within(pending).getByText('Expires Wed, 23 Dec')).toBeInTheDocument()
  const sent = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
  expect(JSON.parse(String(sent?.[1]?.body))).toEqual({ email: 'ravi@example.com' })
})

test('an invite the server refuses shows its message', async () => {
  mockApi({
    [`GET ${STAFF_URL}`]: { status: 200, body: { staff: [], invites: [] } },
    [`POST ${STAFF_URL}/invites`]: {
      status: 409,
      body: { detail: 'They’re already on the check-in staff for this event.' },
    },
  })
  const user = userEvent.setup()
  renderSection()
  await user.type(await screen.findByLabelText('Email address'), 'meera@example.com')
  await user.click(screen.getByRole('button', { name: 'Send invite' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('already on the check-in staff')
})

test('the scan list shows my events, open or not', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'GET /api/checkin/events': {
      status: 200,
      body: [
        {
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
        },
      ],
    },
  })
  renderRoute('/scan')
  const list = await screen.findByRole('list', { name: 'Events to scan' })
  expect(within(list).getByRole('link', { name: /Monsoon Gig/ })).toHaveAttribute(
    'href',
    '/scan/e1',
  )
  expect(within(list).getByText('Check-in open')).toBeInTheDocument()
  expect(within(list).getByText(/Door team/)).toBeInTheDocument()
})

test('with nothing to scan, the list explains how events get there', async () => {
  mockApi({ 'GET /api/auth/me': ME, 'GET /api/checkin/events': { status: 200, body: [] } })
  renderRoute('/scan')
  expect(await screen.findByRole('heading', { name: 'No events to scan' })).toBeInTheDocument()
})

test('accepting an invite joins the door team and links to the scanner', async () => {
  const fetchMock = mockApi({
    'GET /api/auth/me': ME,
    'POST /api/staff/accept': {
      status: 200,
      body: { event_id: 'e1', event_title: 'Monsoon Gig' },
    },
  })
  renderRoute('/staff/accept?token=tok_1234567890abcdef')
  expect(await screen.findByRole('heading', { name: 'You’re on the door team' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Open the scanner' })).toHaveAttribute('href', '/scan/e1')
  const posts = fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/accept'))
  expect(posts).toHaveLength(1)
})

test('an invite for another address says which account to use', async () => {
  mockApi({
    'GET /api/auth/me': ME,
    'POST /api/staff/accept': {
      status: 403,
      body: {
        detail:
          'This invite was sent to a different email address (m***@example.com). Log in with that address to accept it.',
      },
    },
  })
  renderRoute('/staff/accept?token=tok_1234567890abcdef')
  expect(await screen.findByRole('alert')).toHaveTextContent('m***@example.com')
  expect(screen.getByText(/You’re logged in as door@example.com/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Log out' })).toBeInTheDocument()
})

test('the invite link needs a login first', async () => {
  mockApi({
    'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
    'GET /api/auth/providers': { status: 200, body: { google: false } },
  })
  const router = renderRoute('/staff/accept?token=tok_1234567890abcdef')
  expect(await screen.findByRole('heading', { name: /log in/i })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/login')
})
