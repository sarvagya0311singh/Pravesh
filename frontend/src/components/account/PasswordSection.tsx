import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { FormAlert } from '@/components/auth/FormAlert'
import { TextField } from '@/components/auth/TextField'
import { Button } from '@/components/ui/button'
import {
  PASSWORD_MAX,
  PASSWORD_MIN,
  changePassword,
  requestPasswordReset,
  validateNewPassword,
  type User,
} from '@/lib/auth'
import { errorMessage, fieldErrors } from '@/lib/errors'

/** Change the password (current one needed; logs out other devices), or, for an account
 * that only signs in with Google, get a link by email to set one. */
export function PasswordSection({ user }: { user: User }) {
  return (
    <section
      aria-labelledby="password-heading"
      className="rounded-lg border border-border bg-card p-6"
    >
      <h2 id="password-heading" className="text-xl leading-[1.3] font-semibold">
        Password
      </h2>
      {user.has_password ? <ChangePasswordForm /> : <SetPassword email={user.email} />}
    </section>
  )
}

function ChangePasswordForm() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const change = useMutation({ mutationFn: changePassword })
  const server = fieldErrors(change.error)
  const errors = submitted
    ? {
        current_password: current ? undefined : 'Enter your current password.',
        new_password: validateNewPassword(next),
      }
    : {}

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    if (!current || validateNewPassword(next)) return
    change.mutate(
      { current_password: current, new_password: next },
      {
        onSuccess: () => {
          setCurrent('')
          setNext('')
          setSubmitted(false)
        },
      },
    )
  }

  return (
    <form noValidate onSubmit={onSubmit} className="mt-5 flex flex-col gap-4">
      <FormAlert message={Object.keys(server).length ? null : errorMessage(change.error)} />
      {change.isSuccess && (
        <p role="status" className="text-sm text-success">
          {change.data.message}
        </p>
      )}
      <TextField
        label="Current password"
        name="current_password"
        type="password"
        autoComplete="current-password"
        value={current}
        maxLength={PASSWORD_MAX}
        onChange={(e) => setCurrent(e.target.value)}
        error={errors.current_password ?? server.current_password}
      />
      <TextField
        label="New password"
        name="new_password"
        type="password"
        autoComplete="new-password"
        value={next}
        maxLength={PASSWORD_MAX}
        onChange={(e) => setNext(e.target.value)}
        hint={`At least ${PASSWORD_MIN} characters. Other devices will be logged out.`}
        error={errors.new_password ?? server.new_password}
      />
      <div>
        <Button type="submit" variant="secondary" disabled={change.isPending}>
          {change.isPending ? 'Changing…' : 'Change password'}
        </Button>
      </div>
    </form>
  )
}

function SetPassword({ email }: { email: string }) {
  const send = useMutation({ mutationFn: () => requestPasswordReset(email) })
  return (
    <div className="mt-2 flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        You sign in with Google, so your account has no password. Set one to log in with your email
        too.
      </p>
      <FormAlert message={errorMessage(send.error)} />
      {send.isSuccess ? (
        <p role="status" className="text-sm text-success">
          We've sent a link to <span className="break-all">{email}</span>. Open it to choose a
          password. It works for 1 hour.
        </p>
      ) : (
        <div>
          <Button variant="secondary" disabled={send.isPending} onClick={() => send.mutate()}>
            {send.isPending ? 'Sending…' : 'Set a password'}
          </Button>
        </div>
      )}
    </div>
  )
}
