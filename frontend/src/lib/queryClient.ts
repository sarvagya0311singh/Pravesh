import { QueryClient } from '@tanstack/react-query'

import { ApiUnreachableError } from '@/lib/api'

/** Retries after the first try when the API can't be reached: 2, so 3 tries in total. */
export const NETWORK_RETRIES = 2

/**
 * The shared retry rule for queries (D-082, D-083). The API answered with an error (ApiError,
 * such as a 500 or a 404): show it straight away, because asking again gives the same answer.
 * The API couldn't be reached (ApiUnreachableError: offline, or a proxy error page): try twice
 * more. Anything else is a bug in the page, not a flaky network: no retry either.
 */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  return error instanceof ApiUnreachableError && failureCount < NETWORK_RETRIES
}

/** About 0.5s before the second try and 1s before the third. */
export function retryDelay(attempt: number): number {
  return 500 * 2 ** attempt
}

/** The app's QueryClient. Mutations never retry by themselves: a repeated POST could act
 * twice, so the person decides (checkout has its own idempotency key for that). */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: shouldRetry, retryDelay },
      mutations: { retry: false },
    },
  })
}
