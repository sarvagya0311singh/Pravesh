import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'

import { HealthPage } from './HealthPage'

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <HealthPage />
    </QueryClientProvider>,
  )
}

function mockFetch(status: number, body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => Promise.resolve(new Response(JSON.stringify(body), { status }))),
  )
}

afterEach(() => vi.unstubAllGlobals())

test('shows all systems up when the API reports ok', async () => {
  mockFetch(200, { status: 'ok', db: 'ok', redis: 'ok' })
  renderPage()
  expect(await screen.findByText('All systems up')).toBeInTheDocument()
})

test('shows something is down when the API reports 503', async () => {
  mockFetch(503, { status: 'error', db: 'error', redis: 'ok' })
  renderPage()
  expect(await screen.findByText('Something is down')).toBeInTheDocument()
  expect(screen.getByText('Down')).toBeInTheDocument()
})

test('the public production answer (status only) still reads as up', async () => {
  mockFetch(200, { status: 'ok' })
  renderPage()
  expect(await screen.findByText('All systems up')).toBeInTheDocument()
  expect(screen.getAllByText('Unknown')).toHaveLength(2) // database and Redis aren't shown
})
