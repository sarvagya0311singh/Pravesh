import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CircleCheck } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link, useSearchParams } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { buttonVariants } from '@/components/ui/button'
import { ME_KEY, useAuth } from '@/hooks/useAuth'
import { verifyEmail } from '@/lib/auth'
import { errorMessage } from '@/lib/errors'

/**
 * /verify-email?token=…: confirms the address from the emailed link. The token is sent with
 * a POST from the page (not by opening the link), so mail scanners that prefetch links
 * don't use it up.
 */
export function VerifyEmailPage() {
  useEffect(() => {
    document.title = 'Verify your email · Pravesh'
  }, [])
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const verify = useMutation({
    mutationFn: verifyEmail,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ME_KEY }),
  })
  const started = useRef(false)
  const { mutate } = verify

  useEffect(() => {
    if (!token || started.current) return // once, even under StrictMode
    started.current = true
    mutate(token)
  }, [token, mutate])

  const next = user ? (
    <Link to="/account" className={buttonVariants({ size: 'lg', className: 'mt-6 w-full' })}>
      Go to your account
    </Link>
  ) : (
    <Link to="/login" className={buttonVariants({ size: 'lg', className: 'mt-6 w-full' })}>
      Log in
    </Link>
  )

  if (verify.isSuccess) {
    return (
      <AuthLayout title="Email verified">
        <div role="status" className="flex gap-3">
          <CircleCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-success" />
          <p className="text-text-secondary">Thanks. Your email address is confirmed.</p>
        </div>
        {next}
      </AuthLayout>
    )
  }

  if (!token || verify.isError) {
    return (
      <AuthLayout title="We couldn’t verify your email">
        <FormAlert
          message={
            token
              ? errorMessage(verify.error)
              : 'This link isn’t complete. Open the link from your email again.'
          }
        />
        <p className="mt-4 text-sm text-text-secondary">
          {user
            ? 'You can send yourself a new link from your account page.'
            : 'Log in, then send yourself a new link from your account page.'}
        </p>
        {next}
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Verifying your email">
      <p role="status" className="text-text-secondary">
        One moment…
      </p>
    </AuthLayout>
  )
}
