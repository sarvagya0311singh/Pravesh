import { LoaderCircle } from 'lucide-react'
import { Outlet } from 'react-router'

import { useWaking } from '@/lib/wake'

export const WAKE_MESSAGE = 'Waking up the demo server. This can take a minute or two.'

/**
 * Shown while a request has waited more than about 3 seconds for the free demo server, which
 * sleeps when idle (lib/wake.ts, D-085). It covers the page's loading state and goes away as
 * soon as the API answers, so the page appears in its place.
 *
 * Screen readers hear it through a live region that is always in the page (a region added
 * together with its text is often not announced). The visual layer is hidden from them, so
 * the message is read once. The spinner stands still under reduced motion.
 */
export function WakeNotice() {
  const waking = useWaking()
  return (
    <>
      {/* A plain polite live region (not role="status"), so pages keep their own status. */}
      <p aria-live="polite" aria-atomic="true" data-testid="wake-announcer" className="sr-only">
        {waking ? WAKE_MESSAGE : ''}
      </p>
      {waking && (
        <div
          aria-hidden
          data-testid="wake-notice"
          className="fixed inset-0 z-50 flex items-center justify-center bg-background px-5 motion-safe:animate-in motion-safe:duration-200 motion-safe:fade-in"
        >
          <div className="flex max-w-sm flex-col items-center gap-4 text-center">
            <LoaderCircle
              className="size-6 animate-spin text-gold-text motion-reduce:animate-none"
              strokeWidth={1.75}
            />
            <p className="text-base leading-[1.5] font-semibold text-foreground">
              Waking up the demo server.
              <span className="block text-sm font-normal text-muted-foreground">
                This can take a minute or two.
              </span>
            </p>
          </div>
        </div>
      )}
    </>
  )
}

/** The root of every page: the page itself, plus the wake notice above it. */
export function AppShell() {
  return (
    <>
      <Outlet />
      <WakeNotice />
    </>
  )
}
