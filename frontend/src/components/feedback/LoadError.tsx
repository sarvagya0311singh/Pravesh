import { LoaderCircle, RotateCw } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import { ApiUnreachableError } from '@/lib/api'
import { canRetry, errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'

function detail(error: unknown): string {
  if (error instanceof ApiUnreachableError) return 'Check your connection, then try again.'
  return errorMessage(error) ?? 'Something went wrong. Try again in a moment.'
}

/** After a successful retry this component disappears, so keyboard focus would fall back to
 * the page. Move it to the content that replaced it instead: the first heading (or the box
 * itself) in the same container, else the page's heading. */
function focusReplacement(container: HTMLElement | null) {
  requestAnimationFrame(() => {
    const active = document.activeElement
    if (active && active !== document.body) return // something else took focus on purpose
    const scope = container?.isConnected ? container : document.querySelector('main')
    const target =
      scope?.querySelector<HTMLElement>('h1, h2, h3') ??
      (scope instanceof HTMLElement ? scope : null)
    if (!target) return
    if (!target.hasAttribute('tabindex') && !target.matches('a, button, input, select, textarea')) {
      target.setAttribute('tabindex', '-1')
    }
    target.focus({ preventScroll: true })
  })
}

/**
 * "This page or section couldn't load" (D-082, D-083, DESIGN.md "Load errors"). One pattern
 * for every failed page or section load: a short title, what happened, and "Try again", which
 * refetches and is busy meanwhile. No "Try again" where it can't help (403, 404 and other
 * answers that would repeat); `back` is the way out there.
 *
 * `quiet` is the dashboard and admin version: smaller, and a neutral outline button instead of
 * gold. Form and button errors don't use this; they stay next to their form or button.
 *
 * Only for a load with nothing to show. When a background refresh fails while data is on
 * screen, keep showing the data instead.
 */
export function LoadError({
  title,
  error,
  onRetry,
  back,
  quiet = false,
  titleAs: Title = 'p',
  className,
}: {
  title: string
  error: unknown
  onRetry: () => Promise<unknown> | void
  back?: ReactNode
  quiet?: boolean
  titleAs?: 'h1' | 'h2' | 'p'
  className?: string
}) {
  const [busy, setBusy] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const mounted = useRef(true)
  const retryable = canRetry(error)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  // Runs while the box is still in the document, just before it is removed.
  useLayoutEffect(() => {
    const node = root.current
    return () => {
      if (node?.contains(document.activeElement)) focusReplacement(node.parentElement)
    }
  }, [])

  function retry() {
    if (busy) return
    setBusy(true)
    void Promise.resolve(onRetry()).finally(() => {
      if (mounted.current) setBusy(false)
    })
  }

  return (
    <div
      ref={root}
      className={cn(
        'border border-border bg-card',
        quiet ? 'rounded-[10px] p-4' : 'rounded-lg p-6',
        className,
      )}
    >
      <div role="alert">
        <Title
          className={cn(
            'font-semibold',
            quiet ? 'text-sm leading-[1.4]' : 'text-base leading-[1.35]',
            Title === 'h1' && !quiet && 'text-xl leading-[1.3]',
          )}
        >
          {title}
        </Title>
        <p className={cn('mt-1 text-muted-foreground', quiet ? 'text-[13px]' : 'text-sm')}>
          {detail(error)}
        </p>
      </div>
      {(retryable || back) && (
        <div className={cn('flex flex-wrap items-center gap-2', quiet ? 'mt-3' : 'mt-4')}>
          {retryable && (
            <Button
              type="button"
              variant={quiet ? 'outline' : 'default'}
              className={cn(quiet && 'lg:h-10')}
              aria-disabled={busy || undefined}
              onClick={retry}
            >
              {busy ? (
                <LoaderCircle aria-hidden className="animate-spin motion-reduce:animate-none" />
              ) : (
                <RotateCw aria-hidden />
              )}
              {busy ? 'Trying again…' : 'Try again'}
            </Button>
          )}
          {back}
        </div>
      )}
    </div>
  )
}
