import { screen } from '@testing-library/react'

import { mockApi, renderRoute } from '@/test/renderRoute'

const BUYER = {
  id: '0190a1b2-0000-7000-8000-000000000001',
  email: 'asha@example.com',
  name: 'Asha',
  role: 'buyer',
  organiser_name: null,
  email_verified: false,
  has_password: true,
}

afterEach(() => vi.unstubAllGlobals())

test('protected route redirects to /login when logged out', async () => {
  mockApi({
    'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
    'GET /api/auth/providers': { status: 200, body: { google: false } },
  })
  const router = renderRoute('/account')

  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/login')
  expect(router.state.location.state).toEqual({ from: '/account' })
})

test('protected route renders for a logged-in user', async () => {
  mockApi({ 'GET /api/auth/me': { status: 200, body: BUYER } })
  renderRoute('/account')
  expect(await screen.findByRole('heading', { name: 'Your account' })).toBeInTheDocument()
  expect(screen.getAllByText('asha@example.com')).not.toHaveLength(0)
  expect(screen.getByRole('heading', { name: 'Become an organiser' })).toBeInTheDocument()
})

test('organiser pages turn buyers away with a prompt to become an organiser', async () => {
  mockApi({ 'GET /api/auth/me': { status: 200, body: BUYER } })
  renderRoute('/organiser')
  expect(
    await screen.findByRole('heading', { name: 'This page is for organisers' }),
  ).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Become an organiser' })).toHaveAttribute(
    'href',
    '/account#become-organiser',
  )
})

test('organiser pages send logged-out visitors to /login', async () => {
  mockApi({
    'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
    'GET /api/auth/providers': { status: 200, body: { google: false } },
  })
  const router = renderRoute('/organiser/events/new')
  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  expect(router.state.location.state).toEqual({ from: '/organiser/events/new' })
})

test('organiser pages open for organisers', async () => {
  mockApi({
    'GET /api/auth/me': {
      status: 200,
      body: { ...BUYER, role: 'organiser', organiser_name: 'Asha Live' },
    },
    'GET /api/organiser/events': { status: 200, body: [] },
  })
  renderRoute('/organiser')
  expect(await screen.findByRole('heading', { name: 'Your events' })).toBeInTheDocument()
  expect(await screen.findByText('No events yet')).toBeInTheDocument()
})
