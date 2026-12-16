import { useMutation } from '@tanstack/react-query'
import { MailCheck } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { TextField } from '@/components/auth/TextField'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { Button } from '@/components/ui/button'
import { RESET_REQUESTED, requestPasswordReset, validateEmail } from '@/lib/auth'
import { errorMessage } from '@/lib/errors'

/** /forgot-password: always the same answer, so it never tells who has an account (D-051). */
export function ForgotPasswordPage() {
  useEffect(() => {
    document.title = 'Forgot password · Pravesh'
  }, [])
  const [email, setEmail] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const request = useMutation({ mutationFn: requestPasswordReset })
  const error = submitted ? validateEmail(email) : undefined

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    if (validateEmail(email)) return
    request.mutate(email.trim())
  }

  const footer = (
    <Link to="/login" className="font-medium text-gold-text hover:underline">
      Back to log in
    </Link>
  )

  if (request.isSuccess) {
    return (
      <AuthLayout title="Check your email" footer={footer}>
        <div role="status" className="flex gap-3">
          <MailCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-success" />
          <p className="text-text-secondary">{RESET_REQUESTED}</p>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Forgot password?"
      subtitle="Enter your email and we’ll send you a link to choose a new password."
      footer={footer}
    >
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormAlert message={errorMessage(request.error)} />
        <TextField
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={error}
        />
        <Button type="submit" size="lg" className="mt-2 w-full" disabled={request.isPending}>
          {request.isPending ? 'Sending…' : 'Send reset link'}
        </Button>
      </form>
    </AuthLayout>
  )
}
