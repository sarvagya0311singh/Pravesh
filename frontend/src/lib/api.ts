export type PartStatus = 'ok' | 'error'

/** In production the public answer is only `status`; the parts are shown to admins (D-070). */
export interface Health {
  status: PartStatus
  db?: PartStatus
  redis?: PartStatus
}

import {
  browserIsOffline,
  isRetryableMethod,
  retryWait,
  sleep,
  wakeTiming,
  watchRequest,
} from '@/lib/wake'

/** Thrown when the API itself cannot be reached (or did not answer like the API).
 * `afterWaking`: a GET kept trying for minutes while the server woke (lib/wake.ts), so
 * asking again at once won't help. */
export class ApiUnreachableError extends Error {
  readonly afterWaking: boolean

  constructor(afterWaking = false) {
    super('API unreachable')
    this.name = 'ApiUnreachableError'
    this.afterWaking = afterWaking
  }
}

/** The API answered with an error. `message` is safe to show; `fields` maps field → message. */
export class ApiError extends Error {
  readonly status: number
  readonly fields: Record<string, string>
  /** The whole error body, for extra fields such as `order_id`. */
  readonly body: Record<string, unknown>

  constructor(
    status: number,
    message: string,
    fields: Record<string, string> = {},
    body: Record<string, unknown> = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fields = fields
    this.body = body
  }
}

const FALLBACK_MESSAGE = 'Something went wrong on our side. Try again in a moment.'

interface ValidationIssue {
  loc?: unknown[]
  msg?: string
}

/** Turn a FastAPI error body into a message and per-field messages. */
function parseError(status: number, body: unknown): ApiError {
  const raw = (typeof body === 'object' && body !== null ? body : {}) as Record<string, unknown>
  const detail = raw.detail
  if (typeof detail === 'string') return new ApiError(status, detail, {}, raw)
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {}
    for (const issue of detail as ValidationIssue[]) {
      const field = issue.loc?.at(-1)
      if (typeof field === 'string' && !fields[field]) {
        fields[field] = (issue.msg ?? 'Check this field.').replace(/^Value error, /, '')
      }
    }
    return new ApiError(status, 'Check the highlighted fields.', fields, raw)
  }
  return new ApiError(status, FALLBACK_MESSAGE, {}, raw)
}

interface FetchOptions {
  method?: string
  body?: unknown
  signal?: AbortSignal
  headers?: Record<string, string>
}

/**
 * Call the API (same origin: the Vite proxy in development, the Vercel proxy in production).
 * The session cookie travels automatically; the browser adds the Origin header the API
 * checks on non-GET requests.
 *
 * GET requests that can't reach the API are tried again for up to about 3 minutes, because
 * the free demo server may be waking up (lib/wake.ts, D-085). Other methods are sent once.
 */
export async function apiFetch<T>(path: string, options: FetchOptions = {}): Promise<T> {
  const watch = watchRequest()
  try {
    if (!isRetryableMethod(options.method ?? 'GET')) return await fetchOnce<T>(path, options)
    const started = Date.now()
    for (let attempt = 1; ; attempt++) {
      try {
        return await fetchOnce<T>(path, options)
      } catch (err) {
        if (!(err instanceof ApiUnreachableError) || browserIsOffline()) throw err
        if (Date.now() - started >= wakeTiming().giveUpAfterMs) {
          throw new ApiUnreachableError(true)
        }
        await sleep(retryWait(attempt), options.signal)
      }
    }
  } finally {
    watch.done()
  }
}

const NOT_JSON = Symbol('not json')

async function fetchOnce<T>(path: string, options: FetchOptions): Promise<T> {
  const isForm = options.body instanceof FormData
  const hasJson = options.body !== undefined && !isForm
  let res: Response
  try {
    res = await fetch(path, {
      method: options.method ?? 'GET',
      signal: options.signal,
      credentials: 'same-origin',
      // For FormData the browser sets the multipart Content-Type (with its boundary) itself.
      headers: {
        Accept: 'application/json',
        ...(hasJson && { 'Content-Type': 'application/json' }),
        ...options.headers,
      },
      body: isForm
        ? (options.body as FormData)
        : hasJson
          ? JSON.stringify(options.body)
          : undefined,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiUnreachableError()
  }
  if (res.status === 204) return undefined as T
  const body: unknown = await res.json().catch(() => NOT_JSON)
  if (!res.ok) {
    if (body === NOT_JSON && res.status >= 500) throw new ApiUnreachableError()
    throw parseError(res.status, body === NOT_JSON ? null : body)
  }
  // A "successful" answer that isn't JSON didn't come from the API: Render's HTML page while
  // the server starts, or a proxy's page. Treat it as unreachable, never as data.
  if (body === NOT_JSON) throw new ApiUnreachableError()
  return body as T
}

function isHealth(value: unknown): value is Health {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  const part = (k: string) => v[k] === 'ok' || v[k] === 'error'
  return part('status') && ['db', 'redis'].every((k) => v[k] === undefined || part(k))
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
