import { ApiError, ApiUnreachableError } from '@/lib/api'

/** A message that says what happened and what to do, for any error from the API client. */
export function errorMessage(err: unknown): string | null {
  if (!err) return null
  if (err instanceof ApiUnreachableError) {
    return "We couldn't reach Pravesh. Check your connection and try again."
  }
  if (err instanceof ApiError) return err.message
  return 'Something went wrong. Try again in a moment.'
}

export function fieldErrors(err: unknown): Record<string, string> {
  return err instanceof ApiError ? err.fields : {}
}
