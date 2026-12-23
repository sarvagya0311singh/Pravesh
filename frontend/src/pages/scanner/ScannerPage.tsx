import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Camera,
  ChevronLeft,
  History,
  Keyboard,
  Flashlight,
  FlashlightOff,
  WifiOff,
} from 'lucide-react'
import { useCallback, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { ManualCodeForm } from '@/components/scanner/ManualCodeForm'
import { ScanResultScreen, type Shown } from '@/components/scanner/ScanResultScreen'
import { buttonVariants } from '@/components/ui/button'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { useOnline } from '@/hooks/useOnline'
import { useQrCamera, type CameraState } from '@/hooks/useQrCamera'
import { apiFetch, ApiError, ApiUnreachableError } from '@/lib/api'
import {
  fetchCheckinStats,
  fetchScanEvent,
  RECENT_LABEL,
  ScanGate,
  scanTicket,
  undoCheckin,
  type CheckinStats,
  type ScanEvent,
  type ScanInput,
} from '@/lib/checkin'
import { formatEventDateTime, formatTime } from '@/lib/datetime'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'

/** Live counter refresh (D-056); it also refreshes after every scan. */
export const STATS_REFRESH_MS = 15_000
export const OFFLINE_MESSAGE = 'No connection, scans can’t be checked'

const VIBRATE_VALID = 120
const VIBRATE_INVALID = [200, 100, 200, 100, 200]

function vibrate(pattern: number | number[]) {
  try {
    navigator.vibrate?.(pattern)
  } catch {
    // Not supported (iPhone): the screen still says it all.
  }
}

function TopBar({ title, stats }: { title: string; stats?: CheckinStats }) {
  return (
    <header className="relative z-10 flex h-14 shrink-0 items-center gap-2 bg-background/90 pt-[env(safe-area-inset-top)] pr-4 pl-1">
      <Link
        to="/scan"
        aria-label="All events to scan"
        className="inline-flex size-11 press items-center justify-center rounded-lg text-text-secondary hover:text-foreground"
      >
        <ChevronLeft aria-hidden className="size-6" />
      </Link>
      <h1 className="min-w-0 flex-1 truncate text-base font-semibold">{title}</h1>
      <p
        role="status"
        aria-live="polite"
        className="shrink-0 text-sm font-semibold text-foreground tabular-nums"
      >
        {stats ? (
          <>
            {stats.checked_in} / {stats.total}
            <span className="font-normal text-muted-foreground"> checked in</span>
          </>
        ) : (
          <span className="font-normal text-muted-foreground">Loading count…</span>
        )}
      </p>
    </header>
  )
}

const CAMERA_HELP: Record<Exclude<CameraState, 'running' | 'starting'>, string> = {
  denied:
    'Camera access is blocked. Allow the camera for this site in your browser settings, then reload. You can still type ticket codes.',
  insecure:
    'The camera only works over a secure (https) link. Open the scanner through its https address, or type ticket codes.',
  unavailable: 'No camera could be started on this device. You can still type ticket codes.',
}

function ClosedPanel({ event }: { event: ScanEvent }) {
  const [now] = useState(() => Date.now())
  let message: string
  if (event.status === 'cancelled')
    message = 'This event was cancelled, so there’s nothing to scan.'
  else if (now < new Date(event.opens_at).getTime())
    message = `Check-in opens ${formatEventDateTime(event.opens_at, event.timezone)}, 12 hours before the event starts.`
  else
    message = `Check-in closed ${formatEventDateTime(event.closes_at, event.timezone)}, 6 hours after the event ended.`
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
      <h2 className="text-xl font-semibold">Check-in isn’t open</h2>
      <p className="mt-2 max-w-[36ch] text-text-secondary">{message}</p>
      <Link to="/scan" className={cn(buttonVariants({ variant: 'secondary' }), 'mt-6 h-11')}>
        Choose another event
      </Link>
    </div>
  )
}

function RecentScans({ stats, timeZone }: { stats?: CheckinStats; timeZone: string }) {
  if (!stats) return <p className="text-sm text-muted-foreground">Loading…</p>
  if (stats.recent.length === 0)
    return <p className="text-sm text-muted-foreground">No scans yet.</p>
  return (
    <ol aria-label="Last scans" className="flex flex-col divide-y divide-border">
      {stats.recent.map((scan, i) => (
        <li key={`${scan.at}-${i}`} className="flex items-baseline justify-between gap-3 py-2">
          <span className="min-w-0">
            <span
              className={cn(
                'text-sm font-semibold',
                scan.result === 'valid'
                  ? 'text-success'
                  : scan.result === 'undone'
                    ? 'text-foreground'
                    : 'text-danger',
              )}
            >
              {RECENT_LABEL[scan.result]}
            </span>
            <span className="block truncate text-[13px] text-muted-foreground">
              {[scan.code, scan.tier_name, scan.by && `by ${scan.by}`].filter(Boolean).join(' · ')}
            </span>
          </span>
          <span className="shrink-0 text-[13px] text-muted-foreground tabular-nums">
            {formatTime(scan.at, timeZone, false)}
          </span>
        </li>
      ))}
    </ol>
  )
}

function Scanner({ event }: { event: ScanEvent }) {
  const queryClient = useQueryClient()
  const online = useOnline()
  const [shown, setShown] = useState<Shown | null>(null)
  const [panel, setPanel] = useState<'code' | 'recent' | null>(null)
  const [undoDone, setUndoDone] = useState(false)
  const gate = useRef(new ScanGate())
  const busy = useRef(false)
  const statsKey = useMemo(() => ['checkin', event.id, 'stats'], [event.id])

  const { data: stats } = useQuery({
    queryKey: statsKey,
    queryFn: ({ signal }) => fetchCheckinStats(event.id, signal),
    refetchInterval: STATS_REFRESH_MS,
  })
  // Fetched once so the service worker keeps a copy (for offline scanning, a later goal).
  useQuery({
    queryKey: ['tickets', 'public-keys'],
    queryFn: ({ signal }) => apiFetch<unknown>('/api/tickets/public-keys', { signal }),
    staleTime: Infinity,
  })

  const submit = useCallback(
    async (input: ScanInput, text: string | null) => {
      if (busy.current) return
      busy.current = true
      try {
        const scan = await scanTicket(event.id, input)
        vibrate(scan.result === 'valid' ? VIBRATE_VALID : VIBRATE_INVALID)
        setUndoDone(false)
        setShown({ kind: 'scan', scan, text })
      } catch (err) {
        vibrate(VIBRATE_INVALID)
        const message =
          err instanceof ApiUnreachableError
            ? `${OFFLINE_MESSAGE}. Check the connection, then scan again.`
            : (errorMessage(err) ?? 'Try again.')
        setShown({ kind: 'error', message, text })
      } finally {
        if (text) gate.current.mark(text, Date.now())
        busy.current = false
        void queryClient.invalidateQueries({ queryKey: statsKey })
      }
    },
    [event.id, queryClient, statsKey],
  )

  const blocked = !online || shown !== null
  const onRead = useCallback(
    (text: string) => {
      if (blocked || busy.current || !gate.current.accepts(text, Date.now())) return
      void submit({ token: text }, text)
    },
    [blocked, submit],
  )
  const {
    videoRef,
    state: cameraState,
    torchSupported,
    torchOn,
    toggleTorch,
  } = useQrCamera({ enabled: event.is_open, onRead })

  const dismiss = useCallback(() => {
    setShown((current) => {
      if (current?.text) gate.current.mark(current.text, Date.now())
      return null
    })
  }, [])

  const undo = useMutation({
    mutationFn: (ticketId: string) => undoCheckin(event.id, ticketId),
    onSuccess: () => {
      setUndoDone(true)
      void queryClient.invalidateQueries({ queryKey: statsKey })
    },
  })
  const undoTicket = shown?.kind === 'scan' ? shown.scan.ticket : null

  return (
    <div className="fixed inset-0 flex flex-col bg-background">
      <TopBar title={event.title} stats={stats} />
      {!online && (
        <p
          role="alert"
          className="relative z-10 flex items-center gap-2 bg-danger px-4 py-2.5 text-sm font-semibold text-background"
        >
          <WifiOff aria-hidden className="size-4 shrink-0" />
          {OFFLINE_MESSAGE}
        </p>
      )}

      {!event.is_open ? (
        <ClosedPanel event={event} />
      ) : (
        <>
          <div className="relative min-h-0 flex-1 overflow-hidden bg-black">
            <video
              ref={videoRef}
              muted
              playsInline
              aria-label="Camera view"
              className="absolute inset-0 size-full object-cover"
            />
            {cameraState === 'running' || cameraState === 'starting' ? (
              <div
                aria-hidden
                className="absolute top-1/2 left-1/2 aspect-square w-[min(72vw,320px)] -translate-x-1/2 -translate-y-1/2 rounded-2xl border-2 border-foreground/80"
              />
            ) : (
              <div className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center">
                <Camera aria-hidden className="size-10 text-muted-foreground" />
                <p className="mt-3 max-w-[34ch] text-text-secondary">{CAMERA_HELP[cameraState]}</p>
              </div>
            )}
            {cameraState === 'starting' && (
              <p className="absolute inset-x-0 bottom-6 text-center text-sm text-text-secondary">
                Starting the camera…
              </p>
            )}
            {cameraState === 'running' && !panel && (
              <p className="absolute inset-x-0 bottom-6 text-center text-sm font-medium text-foreground/90">
                Point at the ticket’s QR code
              </p>
            )}
          </div>

          {panel && (
            <section className="max-h-[45dvh] shrink-0 overflow-y-auto border-t border-border bg-card px-4 pt-4 pb-3">
              {panel === 'code' ? (
                <ManualCodeForm
                  disabled={!online}
                  onSubmit={(code) => void submit({ code }, null)}
                />
              ) : (
                <RecentScans stats={stats} timeZone={event.timezone} />
              )}
            </section>
          )}

          <nav
            aria-label="Scanner controls"
            className="flex shrink-0 items-center justify-around gap-2 border-t border-border bg-background px-4 pt-2 pb-[calc(8px+env(safe-area-inset-bottom))]"
          >
            {torchSupported && (
              <button
                type="button"
                aria-pressed={torchOn}
                onClick={() => void toggleTorch()}
                className="flex min-h-14 min-w-16 press flex-col items-center justify-center gap-1 rounded-lg text-xs font-medium text-text-secondary aria-pressed:text-gold-text"
              >
                {torchOn ? (
                  <FlashlightOff aria-hidden className="size-6" />
                ) : (
                  <Flashlight aria-hidden className="size-6" />
                )}
                Torch
              </button>
            )}
            <button
              type="button"
              aria-pressed={panel === 'code'}
              onClick={() => setPanel((p) => (p === 'code' ? null : 'code'))}
              className="flex min-h-14 min-w-16 press flex-col items-center justify-center gap-1 rounded-lg text-xs font-medium text-text-secondary aria-pressed:text-gold-text"
            >
              <Keyboard aria-hidden className="size-6" />
              Type code
            </button>
            <button
              type="button"
              aria-pressed={panel === 'recent'}
              onClick={() => setPanel((p) => (p === 'recent' ? null : 'recent'))}
              className="flex min-h-14 min-w-16 press flex-col items-center justify-center gap-1 rounded-lg text-xs font-medium text-text-secondary aria-pressed:text-gold-text"
            >
              <History aria-hidden className="size-6" />
              Last scans
            </button>
          </nav>
        </>
      )}

      {shown && (
        <ScanResultScreen
          shown={shown}
          timeZone={event.timezone}
          canUndo={event.can_undo}
          onDismiss={dismiss}
          undo={{
            pending: undo.isPending,
            done: undoDone,
            error: undo.error ? errorMessage(undo.error) : null,
            run: () => undoTicket && undo.mutate(undoTicket.id),
          }}
        />
      )}
    </div>
  )
}

export function ScannerPage() {
  const { eventId = '' } = useParams()
  const {
    data: event,
    error,
    isPending,
    refetch,
  } = useQuery({
    queryKey: ['checkin', eventId],
    queryFn: ({ signal }) => fetchScanEvent(eventId, signal),
  })
  useDocumentTitle(event ? `Scan · ${event.title}` : 'Scanner')

  if (event) return <Scanner event={event} />
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center px-6 text-center">
      {isPending ? (
        <p role="status" className="text-muted-foreground">
          Opening the scanner…
        </p>
      ) : error instanceof ApiError && error.status === 404 ? (
        <>
          <h1 className="text-xl font-semibold">You can’t scan this event</h1>
          <p className="mt-2 max-w-[36ch] text-text-secondary">
            Only its organiser and the check-in staff they invited can scan its tickets.
          </p>
          <Link to="/scan" className={cn(buttonVariants({ variant: 'secondary' }), 'mt-6 h-11')}>
            Your events to scan
          </Link>
        </>
      ) : (
        <LoadError
          className="w-full max-w-[400px] text-left"
          titleAs="h1"
          title="We couldn’t open the scanner"
          error={error}
          onRetry={() => refetch()}
          back={
            <Link to="/scan" className={buttonVariants({ variant: 'ghost' })}>
              Your events to scan
            </Link>
          }
        />
      )}
    </div>
  )
}
