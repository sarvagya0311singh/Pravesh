/**
 * Waking the demo server (Milestone 14, D-084, D-085).
 *
 * The free Render service sleeps after 15 idle minutes and takes about a minute to start.
 * Meanwhile requests hang, fail with a proxy error (502/503/504) or get Render's HTML
 * "loading" page. This module:
 * - keeps retrying GET (and HEAD) requests that can't reach the API, for up to about
 *   3 minutes, then gives up with the normal "unreachable" error (and its "Try again");
 * - shows the "Waking up the demo server" notice (WakeNotice) while any request has been
 *   waiting for the server for more than about 3 seconds, and hides it as soon as the API
 *   answers.
 *
 * Never retried: other methods (a repeated POST could act twice) and real API answers
 * (ApiError), which show at once (D-082). A browser that knows it is offline fails at once
 * too, instead of pretending a server is waking.
 */

import { useSyncExternalStore } from 'react'

export interface WakeTiming {
  /** Show the notice once a request has waited this long without an answer. */
  noticeAfterMs: number
  /** Stop retrying this long after the first failed try. */
  giveUpAfterMs: number
  /** Waits between tries: 1s, 2s, 4s, then 5s. */
  retryDelaysMs: number[]
}

const DEFAULT_TIMING: WakeTiming = {
  noticeAfterMs: 3000,
  giveUpAfterMs: 3 * 60 * 1000,
  retryDelaysMs: [1000, 2000, 4000, 5000],
}

let timing: WakeTiming = DEFAULT_TIMING

/** Tests use shorter times. */
export function setWakeTiming(next: Partial<WakeTiming> | null): void {
  timing = next ? { ...DEFAULT_TIMING, ...next } : DEFAULT_TIMING
}

export function wakeTiming(): WakeTiming {
  return timing
}

// --- Who is waiting -----------------------------------------------------------------------

let waiting = 0
const listeners = new Set<() => void>()

function emit(): void {
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function isWaking(): boolean {
  return waiting > 0
}

/** True while the notice should show. */
export function useWaking(): boolean {
  return useSyncExternalStore(subscribe, isWaking, () => false)
}

/**
 * Follows one request from its first try to its answer (or giving up). After
 * `noticeAfterMs` without an answer, it counts as waiting for the server.
 */
export function watchRequest(): { done: () => void } {
  let counted = false
  const timer = window.setTimeout(() => {
    counted = true
    waiting += 1
    emit()
  }, timing.noticeAfterMs)
  return {
    done() {
      window.clearTimeout(timer)
      if (counted) {
        counted = false
        waiting -= 1
        emit()
      }
    },
  }
}

/** Forget everything (tests). */
export function resetWake(): void {
  waiting = 0
  emit()
}

// --- Retrying -----------------------------------------------------------------------------

export function isRetryableMethod(method: string): boolean {
  const m = method.toUpperCase()
  return m === 'GET' || m === 'HEAD'
}

export function browserIsOffline(): boolean {
  return typeof navigator !== 'undefined' && navigator.onLine === false
}

/** How long to wait before try number `attempt + 1` (attempt 1 = after the first try). */
export function retryWait(attempt: number): number {
  const delays = timing.retryDelaysMs
  return delays[Math.min(attempt - 1, delays.length - 1)]
}

/** Resolves after `ms`, or rejects at once if the request is cancelled. */
export function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason)
      return
    }
    const timer = window.setTimeout(() => {
      signal?.removeEventListener('abort', onAbort)
      resolve()
    }, ms)
    function onAbort() {
      window.clearTimeout(timer)
      reject(signal?.reason)
    }
    signal?.addEventListener('abort', onAbort, { once: true })
  })
}
