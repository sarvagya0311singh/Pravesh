import { useCallback, useSyncExternalStore } from 'react'

/** Whether a CSS media query matches now, updated live. `fallback` is used where the browser
 * can't tell (jsdom in tests, which has no matchMedia). */
export function useMediaQuery(query: string, fallback = false): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      if (typeof window.matchMedia !== 'function') return () => {}
      const list = window.matchMedia(query)
      list.addEventListener('change', onChange)
      return () => list.removeEventListener('change', onChange)
    },
    [query],
  )
  return useSyncExternalStore(
    subscribe,
    () => (typeof window.matchMedia === 'function' ? window.matchMedia(query).matches : fallback),
    () => fallback,
  )
}

/** Organiser and admin lists: a table from 768px (Tailwind `md`), stacked cards below (D-082,
 * D-083). Only one of the two is rendered, so screen readers never meet the list twice. Tests
 * without matchMedia get the table. */
export function useWideLayout(): boolean {
  return useMediaQuery('(min-width: 768px)', true)
}
