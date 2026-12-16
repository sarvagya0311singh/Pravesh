import type { ReactNode } from 'react'
import { Link, Navigate, Outlet, useLocation } from 'react-router'

import { Button, buttonVariants } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import type { Role } from '@/lib/auth'

function CenteredMessage({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <main className="flex min-h-dvh items-center justify-center px-5">
      <section className="w-full max-w-[400px] rounded-lg border border-border bg-card p-6">
        <h1 className="text-xl leading-[1.3] font-semibold">{title}</h1>
        {children}
      </section>
    </main>
  )
}

function AuthGate({ children }: { children: (role: Role) => ReactNode }) {
  const { user, isLoading, isError, refetch } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <p role="status" className="sr-only">
        Checking your account…
      </p>
    )
  }
  if (isError) {
    return (
      <CenteredMessage title="We couldn't reach Pravesh">
        <p className="mt-2 text-sm text-muted-foreground">Check your connection, then try again.</p>
        <Button className="mt-6 w-full" onClick={() => void refetch()}>
          Try again
        </Button>
      </CenteredMessage>
    )
  }
  if (!user) {
    // Come back here after logging in.
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }
  return <>{children(user.role)}</>
}

/** Route wrapper: logged-in users only; others go to /login and return here afterwards. */
export function RequireAuth() {
  return <AuthGate>{() => <Outlet />}</AuthGate>
}

/** Route wrapper: logged-in users with one of `roles` (e.g. organiser pages). */
export function RequireRole({ roles }: { roles: Role[] }) {
  return (
    <AuthGate>
      {(role) =>
        roles.includes(role) ? (
          <Outlet />
        ) : !roles.includes('organiser') ? (
          <CenteredMessage title="This page is for admins">
            <p className="mt-2 text-sm text-muted-foreground">
              Your account doesn't have admin access.
            </p>
          </CenteredMessage>
        ) : (
          <CenteredMessage title="This page is for organisers">
            <p className="mt-2 text-sm text-muted-foreground">
              Become an organiser from your account to sell tickets to your own events. It takes a
              moment, and you can still buy tickets as usual.
            </p>
            <Link
              to="/account#become-organiser"
              className={buttonVariants({ className: 'mt-6 w-full' })}
            >
              Become an organiser
            </Link>
          </CenteredMessage>
        )
      }
    </AuthGate>
  )
}
