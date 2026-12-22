import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderRoute } from '@/test/renderRoute'

const USER = {
  id: 'u1',
  email: 'asha@example.com',
  name: 'Asha',
  role: 'buyer',
  organiser_name: null,
  email_verified: true,
  has_password: true,
}

const BASE = {
  'GET /api/me/orders': { status: 200, body: [] },
  'GET /api/checkin/events': { status: 200, body: [] },
}

afterEach(() => vi.unstubAllGlobals())

function sentBody(api: ReturnType<typeof mockApi>, path: string): unknown {
  const call = api.mock.calls.find(([url]) => String(url).endsWith(path))
  return JSON.parse(String(call?.[1]?.body))
}

test('a buyer edits their name; there is no organiser name field', async () => {
  const api = mockApi({
    ...BASE,
    'GET /api/auth/me': { status: 200, body: USER },
    'PATCH /api/me': { status: 200, body: { ...USER, name: 'Asha Rao' } },
  })
  const user = userEvent.setup()
  renderRoute('/account')

  const details = await screen.findByRole('region', { name: 'Your details' })
  const name = within(details).getByLabelText('Name')
  expect(within(details).queryByLabelText('Organiser name')).not.toBeInTheDocument()
  expect(screen.getByText("Your email address can't be changed.")).toBeInTheDocument()
  await user.clear(name)
  await user.type(name, 'Asha Rao')
  await user.click(screen.getByRole('button', { name: 'Save details' }))

  expect(await screen.findByText('Saved.')).toBeInTheDocument()
  expect(sentBody(api, '/api/me')).toEqual({ name: 'Asha Rao' })
})

test('an organiser can edit the organiser name too', async () => {
  const organiser = { ...USER, role: 'organiser', organiser_name: 'Live Co' }
  const api = mockApi({
    ...BASE,
    'GET /api/auth/me': { status: 200, body: organiser },
    'PATCH /api/me': { status: 200, body: { ...organiser, organiser_name: 'Bright Lights' } },
  })
  const user = userEvent.setup()
  renderRoute('/account')

  const details = await screen.findByRole('region', { name: 'Your details' })
  const field = within(details).getByLabelText('Organiser name')
  await user.clear(field)
  await user.type(field, 'Bright Lights')
  await user.click(screen.getByRole('button', { name: 'Save details' }))

  expect(await screen.findByText('Saved.')).toBeInTheDocument()
  expect(sentBody(api, '/api/me')).toEqual({ name: 'Asha', organiser_name: 'Bright Lights' })
})

test('changing the password checks the fields and shows the server error', async () => {
  const api = mockApi({
    ...BASE,
    'GET /api/auth/me': { status: 200, body: USER },
    'POST /api/me/password': {
      status: 422,
      body: {
        detail: [
          {
            loc: ['body', 'current_password'],
            msg: "That isn't your current password.",
            type: 'value_error',
          },
        ],
      },
    },
  })
  const user = userEvent.setup()
  renderRoute('/account')

  await user.click(await screen.findByRole('button', { name: 'Change password' }))
  expect(screen.getByText('Enter your current password.')).toBeInTheDocument()
  expect(screen.getByText('Use at least 8 characters.')).toBeInTheDocument()

  await user.type(screen.getByLabelText('Current password'), 'wrong one')
  await user.type(screen.getByLabelText('New password'), 'a new passphrase')
  await user.click(screen.getByRole('button', { name: 'Change password' }))

  expect(await screen.findByText("That isn't your current password.")).toBeInTheDocument()
  expect(sentBody(api, '/api/me/password')).toEqual({
    current_password: 'wrong one',
    new_password: 'a new passphrase',
  })
})

test('a password change that works says other devices were logged out', async () => {
  mockApi({
    ...BASE,
    'GET /api/auth/me': { status: 200, body: USER },
    'POST /api/me/password': {
      status: 200,
      body: { message: "Your password is changed. You're logged out everywhere else." },
    },
  })
  const user = userEvent.setup()
  renderRoute('/account')

  await user.type(await screen.findByLabelText('Current password'), 'correct horse battery')
  await user.type(screen.getByLabelText('New password'), 'a new passphrase')
  await user.click(screen.getByRole('button', { name: 'Change password' }))

  expect(await screen.findByText(/logged out everywhere else/)).toBeInTheDocument()
  expect(screen.getByLabelText('Current password')).toHaveValue('')
})

test('a Google-only account gets "Set a password", which emails a link', async () => {
  const api = mockApi({
    ...BASE,
    'GET /api/auth/me': { status: 200, body: { ...USER, has_password: false } },
    'POST /api/auth/password-reset': { status: 202, body: { message: 'sent' } },
  })
  const user = userEvent.setup()
  renderRoute('/account')

  await user.click(await screen.findByRole('button', { name: 'Set a password' }))

  expect(await screen.findByText(/We've sent a link to/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Current password')).not.toBeInTheDocument()
  expect(sentBody(api, '/api/auth/password-reset')).toEqual({ email: 'asha@example.com' })
})

test('"Scan tickets" shows only for people who can scan an event', async () => {
  mockApi({
    ...BASE,
    'GET /api/auth/me': { status: 200, body: USER },
    'GET /api/checkin/events': {
      status: 200,
      body: [{ id: 'e1', title: 'Monsoon Gig', role: 'staff' }],
    },
  })
  renderRoute('/account')
  expect(await screen.findByRole('link', { name: 'Scan tickets' })).toHaveAttribute('href', '/scan')
  expect(screen.getByText('You can check in guests at 1 event.')).toBeInTheDocument()
})

test('no "Scan tickets" without an event to scan', async () => {
  mockApi({ ...BASE, 'GET /api/auth/me': { status: 200, body: USER } })
  renderRoute('/account')
  await screen.findByRole('region', { name: 'Your details' })
  expect(screen.queryByRole('link', { name: 'Scan tickets' })).not.toBeInTheDocument()
})
