import { Link } from 'react-router'

import { SiteHeader } from '@/components/buyer/SiteHeader'
import { buttonVariants } from '@/components/ui/button'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'

/** Unknown event slugs and unknown paths. */
export function NotFoundPage() {
  useDocumentTitle('Page not found')
  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[640px] px-5 pt-16 pb-16">
        <h1 className="text-[28px] leading-[1.2] font-semibold">We couldn't find that page</h1>
        <p className="mt-3 max-w-[60ch] text-text-secondary">
          The link may be mistyped, or the event may no longer be listed.
        </p>
        <Link to="/" className={buttonVariants({ size: 'lg', className: 'mt-8' })}>
          See what's on
        </Link>
      </main>
    </div>
  )
}
