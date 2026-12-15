import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { GoogleButton } from '@/components/auth/GoogleButton'
import { TextField } from '@/components/auth/TextField'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { PASSWORD_MAX, PASSWORD_MIN, validateEmail } from '@/lib/auth'
import { errorMessage, fieldErrors } from '@/lib/errors'

interface Errors {
  name?: string
  email?: string
  password?: string
}

function validate(name: string, email: string, password: string): Errors {
  return {
    name: name.trim() ? undefined : 'Enter your name.',
    email: validateEmail(email),
    password: !password
      ? 'Choose a password.'
      : password.length < PASSWORD_MIN
        ? `Use at least ${PASSWORD_MIN} characters.`
        : password.length > PASSWORD_MAX
          ? `Use at most ${PASSWORD_MAX} characters.`
          : undefined,
  }
}

export function RegisterPage() {
  const { user, register } = useAuth()
  const location = useLocation()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitted, setSubmitted] = useState(false)

  const from = (location.state as { from?: string } | null)?.from ?? '/account'
  if (user) return <Navigate to={from} replace />

  const errors = submitted ? validate(name, email, password) : {}
  const server = fieldErrors(register.error)

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    const found = validate(name, email, password)
    if (found.name || found.email || found.password) return
    register.mutate({ name: name.trim(), email: email.trim(), password })
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Book tickets in a few taps and keep them all in one place."
      footer={
        <>
          Already have an account?{' '}
          <Link
            to="/login"
            state={location.state}
            className="font-medium text-gold-text hover:underline"
          >
            Log in
          </Link>
        </>
      }
    >
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormAlert message={Object.keys(server).length ? null : errorMessage(register.error)} />
        <TextField
          label="Name"
          name="name"
          autoComplete="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={errors.name ?? server.name}
        />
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
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          hint={`At least ${PASSWORD_MIN} characters.`}
          error={errors.password ?? server.password}
        />
        <Button type="submit" size="lg" className="mt-2 w-full" disabled={register.isPending}>
          {register.isPending ? 'Creating your account…' : 'Create account'}
        </Button>
      </form>
      <GoogleButton />
    </AuthLayout>
  )
}
