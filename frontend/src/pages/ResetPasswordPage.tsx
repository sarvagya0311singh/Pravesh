import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CircleCheck } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { TextField } from '@/components/auth/TextField'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { Button, buttonVariants } from '@/components/ui/button'
import { ME_KEY } from '@/hooks/useAuth'
import { ApiError } from '@/lib/api'
import { PASSWORD_MAX, PASSWORD_MIN, resetPassword } from '@/lib/auth'
import { errorMessage, fieldErrors } from '@/lib/errors'

function validatePassword(password: string): string | undefined {
  if (password.length < PASSWORD_MIN) return `Use at least ${PASSWORD_MIN} characters.`
  if (password.length > PASSWORD_MAX) return `Use at most ${PASSWORD_MAX} characters.`
  return undefined
}

/** /reset-password?token=…: choose a new password from the emailed link (D-051). */
export function ResetPasswordPage() {
  useEffect(() => {
    document.title = 'Choose a new password · Pravesh'
  }, [])
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const queryClient = useQueryClient()
  const [password, setPassword] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const reset = useMutation({
    mutationFn: resetPassword,
    // Other sessions were logged out; ask again who this browser is.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ME_KEY }),
  })

  const askAgain = (
    <Link to="/forgot-password" className="font-medium text-gold-text hover:underline">
      Ask for a new link
    </Link>
  )

  if (!token) {
    return (
      <AuthLayout title="This link isn’t complete" footer={askAgain}>
        <p className="text-text-secondary">
          Open the link from your email again, or ask for a new one.
        </p>
      </AuthLayout>
    )
  }

  if (reset.isSuccess) {
    return (
      <AuthLayout title="Password changed">
        <div role="status" className="flex gap-3">
          <CircleCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-success" />
          <p className="text-text-secondary">
            You can log in with your new password. You’ve been logged out everywhere else.
          </p>
        </div>
        <Link to="/login" className={buttonVariants({ size: 'lg', className: 'mt-6 w-full' })}>
          Log in
        </Link>
      </AuthLayout>
    )
  }

  const error = submitted ? validatePassword(password) : undefined
  const server = fieldErrors(reset.error)
  const badLink = reset.error instanceof ApiError && reset.error.status === 400

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    if (validatePassword(password)) return
    reset.mutate({ token, password })
  }

  return (
    <AuthLayout
      title="Choose a new password"
      subtitle="Setting a new password logs you out on every other device."
      footer={badLink ? askAgain : undefined}
    >
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormAlert message={Object.keys(server).length ? null : errorMessage(reset.error)} />
        <TextField
          label="New password"
          type="password"
          name="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          hint={`At least ${PASSWORD_MIN} characters.`}
          error={error ?? server.password}
        />
        <Button type="submit" size="lg" className="mt-2 w-full" disabled={reset.isPending}>
          {reset.isPending ? 'Saving…' : 'Set new password'}
        </Button>
      </form>
    </AuthLayout>
  )
}
