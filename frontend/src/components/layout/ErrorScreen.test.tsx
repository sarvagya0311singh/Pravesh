import { render, screen } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { AppErrorBoundary } from '@/components/layout/AppErrorBoundary'
import { ErrorScreen } from '@/components/layout/ErrorScreen'
import { RouteError } from '@/components/layout/RouteError'
import { isLoadError } from '@/lib/loadErrors'

function Boom({ error }: { error: Error }): never {
  throw error
}

function renderThrowing(error: Error) {
  const router = createMemoryRouter(
    [{ errorElement: <RouteError />, children: [{ path: '/', element: <Boom error={error} /> }] }],
    { initialEntries: ['/'] },
  )
  render(<RouterProvider router={router} />)
}

beforeEach(() => vi.spyOn(console, 'error').mockImplementation(() => {}))
afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
})

test('a crash shows the friendly screen with Reload and Go home', async () => {
  renderThrowing(new Error('undefined is not a function'))
  expect(await screen.findByRole('heading', { name: 'Something went wrong' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Reload' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Go home' })).toHaveAttribute('href', '/')
})

test('a page that fails to download says so', async () => {
  renderThrowing(
    new TypeError('Failed to fetch dynamically imported module: /assets/AdminPage-x.js'),
  )
  expect(await screen.findByRole('heading', { name: 'This page didn’t load' })).toBeVisible()
})

test('the technical detail never shows in production', () => {
  vi.stubEnv('DEV', false)
  render(<ErrorScreen kind="crash" detail="Error: secret stack at foo.tsx:12" />)
  expect(screen.queryByText(/secret stack/)).not.toBeInTheDocument()
})

test('a crash outside the router is caught too', () => {
  render(
    <AppErrorBoundary>
      <Boom error={new Error('provider broke')} />
    </AppErrorBoundary>,
  )
  expect(screen.getByRole('heading', { name: 'Something went wrong' })).toBeVisible()
})

test.each([
  ['Failed to fetch dynamically imported module: https://x/a.js', true],
  ['Importing a module script failed.', true],
  ['error loading dynamically imported module', true],
  ['Cannot read properties of undefined', false],
])('isLoadError(%s) is %s', (message, expected) => {
  expect(isLoadError(new TypeError(message))).toBe(expected)
})
