import { AlertTriangle, Check, X } from 'lucide-react'
import { useEffect, useRef } from 'react'

import { reasonFor, type ScanResponse } from '@/lib/checkin'
import { formatTime } from '@/lib/datetime'
import { cn } from '@/lib/utils'

/** How long a green "Valid" stays before the scanner is ready again (D-030). */
export const VALID_DISMISS_MS = 3000

export type Shown =
  | { kind: 'scan'; scan: ScanResponse; text: string | null }
  | { kind: 'error'; message: string; text: string | null }

/**
 * The result of a scan, over the whole screen and readable from arm's length in a dark
 * venue (DESIGN.md "Check-in scanner"). Green "Valid" goes by itself after 3 seconds; red
 * results stay until tapped. Every state has an icon and a word, never colour alone.
 */
export function ScanResultScreen({
  shown,
  timeZone,
  canUndo,
  undo,
  onDismiss,
}: {
  shown: Shown
  timeZone: string
  canUndo: boolean
  undo: { pending: boolean; done: boolean; error: string | null; run: () => void }
  onDismiss: () => void
}) {
  const valid = shown.kind === 'scan' && shown.scan.result === 'valid'
  const nextRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    nextRef.current?.focus()
    if (!valid) return
    const timer = window.setTimeout(onDismiss, VALID_DISMISS_MS)
    return () => window.clearTimeout(timer)
  }, [valid, onDismiss])

  let icon = <X aria-hidden strokeWidth={3} className="size-24" />
  let headline = 'Not a valid ticket'
  let lines: string[]
  if (shown.kind === 'error') {
    icon = <AlertTriangle aria-hidden strokeWidth={2.5} className="size-24" />
    headline = 'Couldn’t check this ticket'
    lines = [shown.message]
  } else {
    const { scan } = shown
    if (scan.result === 'valid') {
      icon = <Check aria-hidden strokeWidth={3} className="size-24" />
      headline = 'Valid'
      lines = [scan.first_name ?? '', scan.ticket?.tier_name ?? ''].filter(Boolean)
    } else if (scan.result === 'already_used') {
      headline = 'Already used'
      const when = scan.checked_in_at ? formatTime(scan.checked_in_at, timeZone) : null
      lines = [
        [when && `Checked in at ${when}`, scan.checked_in_by && `by ${scan.checked_in_by}`]
          .filter(Boolean)
          .join(' '),
      ].filter(Boolean)
    } else {
      lines = [reasonFor(scan)]
    }
  }
  const ticket = shown.kind === 'scan' ? shown.scan.ticket : null
  const showUndo = canUndo && shown.kind === 'scan' && shown.scan.result === 'already_used'

  return (
    <div
      role={valid ? 'status' : 'alert'}
      aria-live={valid ? 'polite' : 'assertive'}
      data-result={shown.kind === 'scan' ? shown.scan.result : 'error'}
      onClick={onDismiss}
      className={cn(
        'fixed inset-0 z-50 flex cursor-pointer flex-col items-center justify-center px-6 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] text-center select-none',
        shown.kind === 'error'
          ? 'bg-raised text-foreground'
          : valid
            ? 'bg-success text-background'
            : 'bg-danger text-background',
      )}
    >
      {icon}
      <h2 className="mt-4 text-[56px] leading-none font-bold tracking-tight">{headline}</h2>
      {lines.map((line) => (
        <p key={line} className="mt-4 max-w-[22ch] text-[28px] leading-tight font-semibold">
          {line}
        </p>
      ))}
      {ticket && (
        <p className="mt-4 font-mono text-lg font-semibold tracking-[0.12em] opacity-80">
          {ticket.code}
        </p>
      )}
      {showUndo && (
        <div className="mt-8" onClick={(e) => e.stopPropagation()}>
          {undo.done ? (
            <p className="text-lg font-semibold">Check-in undone. Scan the ticket again.</p>
          ) : (
            <button
              type="button"
              disabled={undo.pending}
              onClick={undo.run}
              className="min-h-11 press rounded-lg border-[1.5px] border-background px-5 text-base font-semibold disabled:opacity-60"
            >
              {undo.pending ? 'Undoing…' : 'Undo check-in'}
            </button>
          )}
          {undo.error && <p className="mt-2 text-base font-semibold">{undo.error}</p>}
        </div>
      )}
      <button
        ref={nextRef}
        type="button"
        onClick={(e) => {
          e.stopPropagation()
          onDismiss()
        }}
        className="absolute inset-x-6 bottom-[calc(24px+env(safe-area-inset-bottom))] min-h-14 press rounded-xl text-lg font-semibold underline-offset-4 outline-current focus-visible:outline-2"
      >
        {valid ? 'Scan next' : 'Tap to scan the next ticket'}
      </button>
    </div>
  )
}
