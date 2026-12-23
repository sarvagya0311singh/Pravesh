import { QueryClientProvider, useMutation } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { apiFetch } from '@/lib/api'
import { createQueryClient, retryDelay, shouldRetry } from '@/lib/queryClient'
import { mockApi, renderRoute } from '@/test/renderRoute'

const LOGGED_OUT = { status: 401, body: { detail: 'You need to log in.' } }
const FILTERS = { status: 200, body: { cities: [], categories: [] } }

function eventListCalls(fetch: ReturnType<typeof mockApi>) {
  return fetch.mock.calls.filter(
    ([input]) => new URL(String(input), 'http://x').pathname === '/api/events',
  ).length
}

test('a server error shows straight away, after one request', async () => {
  const fetch = mockApi({
    'GET /api/auth/me': LOGGED_OUT,
    'GET /api/events/filters': FILTERS,
    'GET /api/events': { status: 500, body: { detail: 'Something went wrong on our side.' } },
  })
  renderRoute('/', createQueryClient())

  expect(await screen.findByText("We couldn't load events")).toBeInTheDocument()
  expect(eventListCalls(fetch)).toBe(1)
})

test('an unreachable API is tried 3 times in total, then shows the error', async () => {
  // No handler for /api/events: the stubbed fetch rejects, as it does when offline.
  const fetch = mockApi({ 'GET /api/auth/me': LOGGED_OUT, 'GET /api/events/filters': FILTERS })
  renderRoute('/', createQueryClient())

  expect(await screen.findByText("We couldn't load events")).toBeInTheDocument()
  expect(eventListCalls(fetch)).toBe(3)
})

function Send() {
  const send = useMutation({ mutationFn: () => apiFetch('/api/things', { method: 'POST' }) })
  return (
    <button type="button" onClick={() => send.mutate()}>
      {send.isError ? 'Failed' : 'Send'}
    </button>
  )
}

test('a mutation is sent once, even when the API is unreachable', async () => {
  const user = userEvent.setup()
  const fetch = mockApi({}) // every request fails as unreachable
  render(
    <QueryClientProvider client={createQueryClient()}>
      <Send />
    </QueryClientProvider>,
  )
  await user.click(screen.getByRole('button', { name: 'Send' }))
  await screen.findByRole('button', { name: 'Failed' })
  await new Promise((resolve) => setTimeout(resolve, retryDelay(0) + retryDelay(1) + 100))
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
})

test('the rule: no retry for API errors, two for an unreachable API, 0.5s then 1s', async () => {
  const { ApiError, ApiUnreachableError } = await import('@/lib/api')
  const server = new ApiError(500, 'x')
  const offline = new ApiUnreachableError()
  expect(shouldRetry(0, server)).toBe(false)
  expect([0, 1, 2].map((n) => shouldRetry(n, offline))).toEqual([true, true, false])
  expect(shouldRetry(0, new TypeError('bug'))).toBe(false)
  expect([retryDelay(0), retryDelay(1)]).toEqual([500, 1000])
})
