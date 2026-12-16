import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useSearchParams } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { GoogleButton } from '@/components/auth/GoogleButton'
import { TextField } from '@/components/auth/TextField'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { googleErrorMessage, validateEmail } from '@/lib/auth'
import { errorMessage, fieldErrors } from '@/lib/errors'

interface Errors {
  email?: string
  password?: string
}

function validate(email: string, password: string): Errors {
  return {
    email: validateEmail(email),
    password: password ? undefined : 'Enter your password.',
  }
}

export function LoginPage() {
  const { user, login } = useAuth()
  const location = useLocation()
  const [params] = useSearchParams()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitted, setSubmitted] = useState(false)

  const from = (location.state as { from?: string } | null)?.from ?? '/account'
  if (user) return <Navigate to={from} replace />

  const errors = submitted ? validate(email, password) : {}
  const server = fieldErrors(login.error)
  const googleError =
    params.get('error') === 'google' ? googleErrorMessage(params.get('reason')) : null
  const alert = errorMessage(login.error) ?? (login.isIdle ? googleError : null)

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    const found = validate(email, password)
    if (found.email || found.password) return
    login.mutate({ email: email.trim(), password })
  }

  return (
    <AuthLayout
      title="Log in"
      subtitle="Welcome back. Your tickets are waiting."
      footer={
        <>
          New to Pravesh?{' '}
          <Link
            to="/register"
            state={location.state}
            className="font-medium text-gold-text hover:underline"
          >
            Create an account
          </Link>
        </>
      }
    >
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormAlert message={Object.keys(server).length ? null : alert} />
        <TextField
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email ?? server.email}
        />
        <TextField
          label="Password"
          type="password"
          name="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password ?? server.password}
        />
        <Link
          to="/forgot-password"
          className="-mt-2 inline-flex min-h-11 items-center self-end text-sm font-medium text-gold-text hover:underline"
        >
          Forgot password?
        </Link>
        <Button type="submit" size="lg" className="mt-2 w-full" disabled={login.isPending}>
          {login.isPending ? 'Logging in…' : 'Log in'}
        </Button>
      </form>
      <GoogleButton />
    </AuthLayout>
  )
}
