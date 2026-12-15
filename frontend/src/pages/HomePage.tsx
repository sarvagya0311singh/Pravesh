import { Link } from 'react-router'

import { buttonVariants } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'

/** Placeholder home until the event list exists (Milestone 4). */
export function HomePage() {
  const { user, isLoading } = useAuth()

  return (
    <main className="flex min-h-dvh items-center justify-center px-5">
      <section className="w-full max-w-[400px] text-center">
        <h1 className="font-display text-[40px] leading-[1.05] font-bold text-bulb">Pravesh</h1>
        <p className="mt-3 text-text-secondary">
          Tickets for the best nights out. Events coming soon.
        </p>
        <div className="mt-8 flex flex-col gap-3">
          {isLoading ? null : user ? (
            <Link to="/account" className={buttonVariants({ size: 'lg' })}>
              Go to your account
            </Link>
          ) : (
            <>
              <Link to="/login" className={buttonVariants({ size: 'lg' })}>
                Log in
              </Link>
              <Link to="/register" className={buttonVariants({ variant: 'secondary', size: 'lg' })}>
                Create an account
              </Link>
            </>
          )}
        </div>
        <Link
          to="/health"
          className="mt-8 inline-flex min-h-11 items-center text-sm text-muted-foreground hover:text-foreground"
        >
          System status
        </Link>
      </section>
    </main>
  )
}
