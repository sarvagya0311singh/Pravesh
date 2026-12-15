import { Link } from 'react-router'

import { Wordmark } from '@/components/layout/Wordmark'
import { useAuth } from '@/hooks/useAuth'

/** Placeholder for the organiser dashboard (Milestone 3: events and ticket tiers). */
export function OrganiserHomePage() {
  const { user } = useAuth()
  return (
    <div className="min-h-dvh px-6 pt-3 pb-10">
      <header className="mx-auto flex max-w-[1280px] items-center justify-between">
        <Wordmark />
        <Link
          to="/account"
          className="inline-flex min-h-11 items-center text-sm text-muted-foreground hover:text-foreground"
        >
          Your account
        </Link>
      </header>
      <main className="mx-auto mt-6 max-w-[1280px]">
        <h1 className="text-xl leading-[1.3] font-semibold">
          {user?.organiser_name ?? 'Organiser'} dashboard
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Creating events and ticket tiers arrives in the next milestone.
        </p>
      </main>
    </div>
  )
}
