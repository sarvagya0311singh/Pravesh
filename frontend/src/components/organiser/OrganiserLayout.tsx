import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { Wordmark } from '@/components/layout/Wordmark'
import { useAuth } from '@/hooks/useAuth'

/** Organiser dashboard frame: desktop-first, quiet (DESIGN.md "Organiser dashboard"). */
export function OrganiserLayout({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return (
    <div className="min-h-dvh">
      <header className="border-b border-border">
        <div className="mx-auto flex h-14 max-w-[1280px] items-center justify-between px-6">
          <div className="flex items-center gap-6">
            <Wordmark />
            <Link
              to="/organiser"
              className="inline-flex min-h-11 items-center text-sm font-medium text-foreground"
            >
              Events
            </Link>
          </div>
          <Link
            to="/account"
            className="inline-flex min-h-11 items-center text-sm text-muted-foreground hover:text-foreground"
          >
            {user?.organiser_name ?? user?.name ?? 'Your account'}
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-[1280px] px-6 pt-8 pb-16">{children}</main>
    </div>
  )
}
