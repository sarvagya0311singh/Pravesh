import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { routes } from '@/routes'

type Reply = { status: number; body?: unknown }
type Handler = (init: RequestInit | undefined) => Reply

/**
 * Stub fetch with a table of "METHOD /path" → reply. Unlisted calls fail the test loudly.
 * Returns the mock so tests can inspect calls.
 */
export function mockApi(handlers: Record<string, Reply | Handler>) {
  const fn = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    const key = `${init?.method ?? 'GET'} ${url.pathname}`
    const handler = handlers[key]
    if (!handler) return Promise.reject(new Error(`Unexpected request: ${key}`))
    const reply = typeof handler === 'function' ? handler(init) : handler
    const body = reply.body === undefined ? null : JSON.stringify(reply.body)
    return Promise.resolve(new Response(body, { status: reply.status }))
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

/** Render the real route table at `path`, with a fresh query cache. Pass the app's own client
 * (`createQueryClient()`) to test its retry rules; the default never retries, for speed. */
export function renderRoute(
  path: string,
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } }),
) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

/** Pretend to be a phone (narrower than 768px): `matchMedia` says no to min-width queries.
 * Undo with `vi.unstubAllGlobals()`. */
export function stubPhone() {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: !query.includes('min-width'),
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
}
