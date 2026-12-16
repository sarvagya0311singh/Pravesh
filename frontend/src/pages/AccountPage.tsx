import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { OrdersList } from '@/components/buyer/OrdersList'
import { TextField } from '@/components/auth/TextField'
import { VerifyEmailNotice } from '@/components/auth/VerifyEmailNotice'
import { Wordmark } from '@/components/layout/Wordmark'
import { Button, buttonVariants } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { ROLE_LABEL, type User } from '@/lib/auth'
import { errorMessage, fieldErrors } from '@/lib/errors'

function OrganiserSection({ user }: { user: User }) {
  const { becomeOrganiser } = useAuth()
  const [name, setName] = useState('')
  const [error, setError] = useState<string>()

  if (user.role !== 'buyer') {
    return (
      <section className="rounded-lg border border-border bg-card p-6">
        <h2 className="text-xl leading-[1.3] font-semibold">Organiser</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          You sell tickets as{' '}
          <span className="text-foreground">{user.organiser_name ?? 'an organiser'}</span>.
        </p>
        <Link
          to="/organiser"
          className={buttonVariants({ variant: 'secondary', className: 'mt-5 w-full' })}
        >
          Open the organiser dashboard
        </Link>
      </section>
    )
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (!name.trim()) {
      setError('Enter the name buyers will see.')
      return
    }
    setError(undefined)
    becomeOrganiser.mutate({ organiser_name: name.trim() })
  }

  const server = fieldErrors(becomeOrganiser.error)
  return (
    <section
      id="become-organiser"
      className="scroll-mt-6 rounded-lg border border-border bg-card p-6"
    >
      <h2 className="text-xl leading-[1.3] font-semibold">Become an organiser</h2>
      <p className="mt-2 text-sm text-muted-foreground">
        Sell tickets to your own events. You can still buy tickets as usual.
      </p>
      <form noValidate onSubmit={onSubmit} className="mt-5 flex flex-col gap-4">
        <FormAlert
          message={Object.keys(server).length ? null : errorMessage(becomeOrganiser.error)}
        />
        <TextField
          label="Organiser name"
          name="organiser_name"
          autoComplete="organization"
          value={name}
          onChange={(e) => setName(e.target.value)}
          hint="Shown to buyers on your event pages."
          error={error ?? server.organiser_name}
        />
        <Button type="submit" className="w-full" disabled={becomeOrganiser.isPending}>
          {becomeOrganiser.isPending ? 'Switching on…' : 'Become an organiser'}
        </Button>
      </form>
    </section>
  )
}

export function AccountPage() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  if (!user) return null // RequireAuth guarantees a user

  return (
    <div className="min-h-dvh px-5 pt-3 pb-10">
      <header className="mx-auto flex max-w-[640px] items-center justify-between">
        <Wordmark />
        <div className="flex items-center gap-1">
          <Link
            to="/tickets"
            className="inline-flex min-h-11 press items-center px-2 text-sm font-medium text-text-secondary hover:text-foreground"
          >
            My tickets
          </Link>
          <Button
            variant="ghost"
            disabled={logout.isPending}
            onClick={() => logout.mutate(undefined, { onSuccess: () => navigate('/') })}
          >
            {logout.isPending ? 'Logging out…' : 'Log out'}
          </Button>
        </div>
      </header>
      <main className="mx-auto mt-6 flex max-w-[640px] flex-col gap-4">
        <h1 className="text-xl leading-[1.3] font-semibold">Your account</h1>
        <FormAlert message={errorMessage(logout.error)} />
        {!user.email_verified && <VerifyEmailNotice user={user} />}
        <section className="rounded-lg border border-border bg-card p-6">
          <dl className="grid gap-4">
            <div>
              <dt className="text-[13px] font-medium text-muted-foreground">Name</dt>
              <dd className="mt-0.5 text-[17px] leading-[1.35] font-semibold">{user.name}</dd>
            </div>
            <div>
              <dt className="text-[13px] font-medium text-muted-foreground">Email</dt>
              <dd className="mt-0.5 break-all text-text-secondary">{user.email}</dd>
            </div>
            <div>
              <dt className="text-[13px] font-medium text-muted-foreground">Account type</dt>
              <dd className="mt-1.5">
                <span className="bg-raised inline-flex h-7 items-center rounded-full border border-border px-3 text-[13px] font-medium text-text-secondary">
                  {ROLE_LABEL[user.role]}
                </span>
              </dd>
            </div>
          </dl>
        </section>
        <OrdersList />
        <OrganiserSection user={user} />
      </main>
    </div>
  )
}
