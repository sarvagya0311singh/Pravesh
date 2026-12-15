export type PartStatus = 'ok' | 'error'

export interface Health {
  status: PartStatus
  db: PartStatus
  redis: PartStatus
}

/** Thrown when the API itself cannot be reached (or did not answer like the API). */
export class ApiUnreachableError extends Error {
  constructor() {
    super('API unreachable')
    this.name = 'ApiUnreachableError'
  }
}

function isHealth(value: unknown): value is Health {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return ['status', 'db', 'redis'].every((k) => v[k] === 'ok' || v[k] === 'error')
}

/**
 * GET /api/health. The API answers 200 when everything is up and 503 when the database or
 * Redis is down; both carry a JSON body. Anything else means the API itself is down.
 */
export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  let res: Response
  try {
    res = await fetch('/api/health', { signal, headers: { Accept: 'application/json' } })
  } catch {
    throw new ApiUnreachableError()
  }
  const body: unknown = await res.json().catch(() => null)
  if ((res.ok || res.status === 503) && isHealth(body)) return body
  throw new ApiUnreachableError()
}
