import { Link, useLocation } from 'react-router'

import { DemoBanner } from '@/components/demo/DemoNotices'
import { Wordmark } from '@/components/layout/Wordmark'
import { useAuth } from '@/hooks/useAuth'
import { cn } from '@/lib/utils'

const navLink =
  'press inline-flex min-h-11 items-center px-2 text-sm font-medium text-text-secondary hover:text-foreground'

/** Buyer header: the wordmark, then Log in, or My tickets and Account (and Organiser). On
 * the demo site a slim notice sits above it (D-077). */
export function SiteHeader({ className }: { className?: string }) {
  const { user, isLoading } = useAuth()
  const location = useLocation()
  const isOrganiser = user?.role === 'organiser' || user?.role === 'admin'

  return (
    <header className={cn('border-b border-border', className)}>
      <DemoBanner />
      <div className="mx-auto flex h-14 max-w-[640px] items-center justify-between px-5 lg:max-w-[1120px]">
        <Wordmark />
        <nav aria-label="Account" className="flex items-center gap-1">
          {isLoading ? null : user ? (
            <>
              {isOrganiser && (
                <Link to="/organiser" className={navLink}>
                  Organiser
                </Link>
              )}
              <Link to="/tickets" className={navLink}>
                My tickets
              </Link>
              <Link to="/account" className={navLink}>
                Account
              </Link>
            </>
          ) : (
            <Link
              to="/login"
              state={{ from: location.pathname + location.search }}
              className={cn(navLink, 'text-gold-text hover:text-gold-text')}
            >
              Log in
            </Link>
          )}
        </nav>
      </div>
    </header>
  )
}
