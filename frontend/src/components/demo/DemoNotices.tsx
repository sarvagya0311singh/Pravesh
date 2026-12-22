import { ExternalLink, FlaskConical } from 'lucide-react'

import { useDemoMode } from '@/hooks/useSite'
import { RAZORPAY_TEST_DETAILS_URL } from '@/lib/site'
import { cn } from '@/lib/utils'

/** The slim strip above the buyer header on the demo site (D-077). Calm on purpose: it
 * informs, it doesn't warn. Not shown on the scanner or the ticket QR page. The mobile event
 * page has no header, so it shows the strip on its own above the hero (D-079). */
export function DemoBanner({ className }: { className?: string }) {
  if (!useDemoMode()) return null
  return (
    <p
      role="note"
      className={cn(
        'flex items-center justify-center gap-2 border-b border-border bg-card px-5 py-2 text-center text-[13px] leading-[1.4] text-muted-foreground',
        className,
      )}
    >
      <FlaskConical aria-hidden className="size-4 shrink-0" />
      Demo site: events aren’t real and no money is charged.
    </p>
  )
}

/** Under "Pay" on the demo site: which details to type into Razorpay's test window. */
export function DemoPaymentHint({ className }: { className?: string }) {
  if (!useDemoMode()) return null
  return (
    <p className={cn('text-center text-sm leading-[1.45] text-muted-foreground', className)}>
      This is a demo, so use Razorpay’s{' '}
      <a
        href={RAZORPAY_TEST_DETAILS_URL}
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center gap-1 font-medium text-gold-text underline-offset-4 hover:underline"
      >
        test card or UPI details
        <ExternalLink aria-hidden className="size-3.5" />
        <span className="sr-only">(opens in a new tab)</span>
      </a>
      . No real money is taken.
    </p>
  )
}

/** After "we've emailed your tickets" on the demo site. */
export function DemoEmailNote() {
  if (!useDemoMode()) return null
  return <> Emails may not arrive on this demo site, but your tickets are always in My tickets.</>
}
