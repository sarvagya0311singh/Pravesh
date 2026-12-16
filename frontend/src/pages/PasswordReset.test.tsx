import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { RESET_REQUESTED } from '@/lib/auth'
import { mockApi, renderRoute } from '@/test/renderRoute'

const LOGGED_OUT = {
  'GET /api/auth/me': { status: 401, body: { detail: 'You need to log in.' } },
  'GET /api/auth/providers': { status: 200, body: { google: false } },
}

const USER = {
  id: 'u1',
  email: 'asha@example.com',
  name: 'Asha',
  role: 'buyer',
  organiser_name: null,
  email_verified: false,
  has_password: true,
}

afterEach(() => vi.unstubAllGlobals())

test('log in links to forgot password', async () => {
  mockApi(LOGGED_OUT)
  renderRoute('/login')
  expect(await screen.findByRole('link', { name: 'Forgot password?' })).toHaveAttribute(
    'href',
    '/forgot-password',
  )
})

test.each(['asha@example.com', 'nobody@example.com'])(
  'forgot password shows the same message for %s',
  async (email) => {
    const api = mockApi({
      ...LOGGED_OUT,
      // Whatever the server says, the page shows its own fixed message.
      'POST /api/auth/password-reset': {
        status: 202,
        body: { message: email.startsWith('asha') ? 'known' : 'unknown' },
      },
    })
    const user = userEvent.setup()
    renderRoute('/forgot-password')

    await user.type(await screen.findByLabelText('Email'), email)
    await user.click(screen.getByRole('button', { name: 'Send reset link' }))

    expect(await screen.findByRole('heading', { name: 'Check your email' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(RESET_REQUESTED)
    expect(screen.queryByText(/known/)).not.toBeInTheDocument()
    const sent = api.mock.calls.find(([url]) => String(url).endsWith('/password-reset'))
    expect(JSON.parse(String(sent?.[1]?.body))).toEqual({ email })
  },
)

test('forgot password shows the rate limit', async () => {
  mockApi({
    ...LOGGED_OUT,
    'POST /api/auth/password-reset': {
      status: 429,
      body: { detail: 'Too many reset requests. Try again in 60 minutes.' },
    },
  })
  const user = userEvent.setup()
  renderRoute('/forgot-password')
  await user.type(await screen.findByLabelText('Email'), 'asha@example.com')
  await user.click(screen.getByRole('button', { name: 'Send reset link' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Too many reset requests.')
})

test('reset password sets the new password from the link', async () => {
  const api = mockApi({
    ...LOGGED_OUT,
    'POST /api/auth/password-reset/confirm': { status: 200, body: { message: 'ok' } },
  })
  const user = userEvent.setup()
  renderRoute('/reset-password?token=tok_1234567890abcdef')

  await user.type(await screen.findByLabelText('New password'), 'short')
  await user.click(screen.getByRole('button', { name: 'Set new password' }))
  expect(screen.getByText('Use at least 8 characters.')).toBeInTheDocument()

  await user.type(screen.getByLabelText('New password'), ' and longer')
  await user.click(screen.getByRole('button', { name: 'Set new password' }))
  expect(await screen.findByRole('heading', { name: 'Password changed' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Log in' })).toHaveAttribute('href', '/login')
  const sent = api.mock.calls.find(([url]) => String(url).endsWith('/confirm'))
  expect(JSON.parse(String(sent?.[1]?.body))).toEqual({
    token: 'tok_1234567890abcdef',
    password: 'short and longer',
  })
})

test('an expired reset link offers a new one', async () => {
  mockApi({
    ...LOGGED_OUT,
    'POST /api/auth/password-reset/confirm': {
      status: 400,
      body: { detail: 'This link has expired or was already used. Ask for a new one.' },
    },
  })
  const user = userEvent.setup()
  renderRoute('/reset-password?token=tok_1234567890abcdef')
  await user.type(await screen.findByLabelText('New password'), 'a long new password')
  await user.click(screen.getByRole('button', { name: 'Set new password' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('expired or was already used')
  expect(screen.getByRole('link', { name: 'Ask for a new link' })).toHaveAttribute(
    'href',
    '/forgot-password',
  )
})

test('the verify link confirms the email once', async () => {
  const api = mockApi({
    'GET /api/auth/me': { status: 200, body: USER },
    'POST /api/auth/verify-email': { status: 200, body: { ...USER, email_verified: true } },
  })
  renderRoute('/verify-email?token=tok_1234567890abcdef')
  expect(await screen.findByRole('heading', { name: 'Email verified' })).toBeInTheDocument()
  const posts = api.mock.calls.filter(([url]) => String(url).endsWith('/verify-email'))
  expect(posts).toHaveLength(1)
})

test('a used verify link says so', async () => {
  mockApi({
    ...LOGGED_OUT,
    'POST /api/auth/verify-email': {
      status: 400,
      body: { detail: 'This link has expired or was already used. Ask for a new one.' },
    },
  })
  renderRoute('/verify-email?token=tok_1234567890abcdef')
  expect(
    await screen.findByRole('heading', { name: 'We couldn’t verify your email' }),
  ).toBeInTheDocument()
  expect(screen.getByRole('alert')).toHaveTextContent('expired or was already used')
})

test('the account page asks to verify and can send a new link', async () => {
  mockApi({
    'GET /api/auth/me': { status: 200, body: USER },
    'GET /api/me/orders': { status: 200, body: [] },
    'POST /api/auth/verify-email/resend': {
      status: 202,
      body: { message: 'We’ve sent a new link to asha@example.com. It works for 24 hours.' },
    },
  })
  const user = userEvent.setup()
  renderRoute('/account')
  expect(await screen.findByRole('heading', { name: 'Verify your email' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Send a new link' }))
  expect(await screen.findByText(/We’ve sent a new link/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Send a new link' })).not.toBeInTheDocument()
})

test('a verified account has no verify notice', async () => {
  mockApi({
    'GET /api/auth/me': { status: 200, body: { ...USER, email_verified: true } },
    'GET /api/me/orders': { status: 200, body: [] },
  })
  renderRoute('/account')
  expect(await screen.findByRole('heading', { name: 'Your account' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Verify your email' })).not.toBeInTheDocument()
})
