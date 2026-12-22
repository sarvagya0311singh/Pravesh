import { useQuery } from '@tanstack/react-query'
import { ScanLine } from 'lucide-react'
import { Link } from 'react-router'

import { buttonVariants } from '@/components/ui/button'
import { fetchScanEvents } from '@/lib/checkin'

/** "Scan tickets", only for people who can scan at least one event (organisers of a
 * published event, or door staff). */
export function ScanSection() {
  const events = useQuery({
    queryKey: ['checkin', 'events'],
    queryFn: ({ signal }) => fetchScanEvents(signal),
    staleTime: 5 * 60_000,
    retry: false,
  })
  const count = events.data?.length ?? 0
  if (count === 0) return null

  return (
    <section aria-labelledby="scan-heading" className="rounded-lg border border-border bg-card p-6">
      <h2 id="scan-heading" className="text-xl leading-[1.3] font-semibold">
        Check-in
      </h2>
      <p className="mt-2 text-sm text-muted-foreground">
        You can check in guests at {count === 1 ? '1 event' : `${count} events`}.
      </p>
      <Link
        to="/scan"
        className={buttonVariants({ variant: 'secondary', size: 'lg', className: 'mt-5 w-full' })}
      >
        <ScanLine aria-hidden />
        Scan tickets
      </Link>
    </section>
  )
}
