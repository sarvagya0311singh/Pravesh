import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router'

import { Wordmark } from '@/components/layout/Wordmark'
import { useAuth } from '@/hooks/useAuth'
import { cn } from '@/lib/utils'

const navItem = ({ isActive }: { isActive: boolean }) =>
  cn(
    'inline-flex min-h-11 items-center text-sm font-medium transition-colors duration-(--pv-color-duration)',
    isActive ? 'text-gold-text' : 'text-muted-foreground hover:text-foreground',
  )

/** Organiser dashboard frame: desktop-first, quiet (DESIGN.md "Organiser dashboard"). */
export function OrganiserLayout({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return (
    <div className="min-h-dvh">
      <header className="border-b border-border">
        <div className="mx-auto flex h-14 max-w-[1280px] items-center justify-between px-6">
          <div className="flex items-center gap-6">
            <Wordmark />
            <NavLink to="/organiser" end className={navItem}>
              Events
            </NavLink>
            {user?.role === 'admin' && (
              <NavLink to="/admin" className={navItem}>
                Admin
              </NavLink>
            )}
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
