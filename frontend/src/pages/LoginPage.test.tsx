import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderRoute } from '@/test/renderRoute'

const LOGGED_OUT = {
  'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
  'GET /api/auth/providers': { status: 200, body: { google: false } },
}

const USER = {
  id: '0190a1b2-0000-7000-8000-000000000001',
  email: 'asha@example.com',
  name: 'Asha',
  role: 'buyer',
  organiser_name: null,
  email_verified: false,
  has_password: true,
}

afterEach(() => vi.unstubAllGlobals())

test('shows inline errors and does not call the API when fields are empty or invalid', async () => {
  const fetch = mockApi(LOGGED_OUT)
  const user = userEvent.setup()
  renderRoute('/login')

  await user.click(await screen.findByRole('button', { name: 'Log in' }))
  expect(screen.getByText('Enter your email.')).toBeInTheDocument()
  expect(screen.getByText('Enter your password.')).toBeInTheDocument()
  expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')

  await user.type(screen.getByLabelText('Email'), 'not-an-email')
  expect(screen.getByText('Enter a valid email, like name@example.com.')).toBeInTheDocument()

  const loginCalls = fetch.mock.calls.filter(([url]) => String(url) === '/api/auth/login')
  expect(loginCalls).toHaveLength(0)
})

test('shows the generic error when the email or password is wrong', async () => {
  mockApi({
    ...LOGGED_OUT,
    'POST /api/auth/login': { status: 401, body: { detail: 'Wrong email or password.' } },
  })
  const user = userEvent.setup()
  renderRoute('/login')

  await user.type(await screen.findByLabelText('Email'), 'asha@example.com')
  await user.type(screen.getByLabelText('Password'), 'wrong password')
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Wrong email or password.')
})

test('shows the rate-limit message from the API', async () => {
  mockApi({
    ...LOGGED_OUT,
    'POST /api/auth/login': {
      status: 429,
      body: { detail: 'Too many failed attempts. Try again in 15 minutes.' },
    },
  })
  const user = userEvent.setup()
  renderRoute('/login')

  await user.type(await screen.findByLabelText('Email'), 'asha@example.com')
  await user.type(screen.getByLabelText('Password'), 'whatever1')
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Try again in 15 minutes.')
})

test('logs in and goes to the account page', async () => {
  const fetch = mockApi({
    ...LOGGED_OUT,
    'POST /api/auth/login': { status: 200, body: USER },
  })
  const user = userEvent.setup()
  const router = renderRoute('/login')

  await user.type(await screen.findByLabelText('Email'), ' asha@example.com ')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByRole('heading', { name: 'Your account' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/account')
  const [, init] = fetch.mock.calls.find(([url]) => String(url) === '/api/auth/login')!
  expect(JSON.parse(String(init?.body))).toEqual({
    email: 'asha@example.com',
    password: 'correct horse',
  })
})

test('shows the Google button only when Google sign-in is enabled', async () => {
  mockApi({ ...LOGGED_OUT, 'GET /api/auth/providers': { status: 200, body: { google: true } } })
  renderRoute('/login')
  const google = await screen.findByRole('link', { name: 'Continue with Google' })
  expect(google).toHaveAttribute('href', '/api/auth/google/login')
})

test('hides the Google button when Google sign-in is disabled', async () => {
  mockApi(LOGGED_OUT)
  renderRoute('/login')
  await screen.findByRole('button', { name: 'Log in' })
  await new Promise((r) => setTimeout(r, 0))
  expect(screen.queryByRole('link', { name: 'Continue with Google' })).not.toBeInTheDocument()
})

test('explains a failed Google sign-in', async () => {
  mockApi(LOGGED_OUT)
  renderRoute('/login?error=google&reason=unverified_email')
  expect(await screen.findByRole('alert')).toHaveTextContent("Your Google email isn't verified")
})
