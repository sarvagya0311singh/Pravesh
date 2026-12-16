import { useMutation } from '@tanstack/react-query'
import { CircleCheck } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link, useSearchParams } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { Button, buttonVariants } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { ApiError } from '@/lib/api'
import { acceptStaffInvite } from '@/lib/checkin'
import { errorMessage } from '@/lib/errors'

/**
 * /staff/accept?token=… (behind login): joins an event's check-in staff from the emailed
 * invite (D-054). The token is POSTed from the page, once, like the verify link.
 */
export function StaffAcceptPage() {
  useDocumentTitle('Join the door team')
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const { user, logout } = useAuth()
  const accept = useMutation({ mutationFn: acceptStaffInvite })
  const started = useRef(false)
  const { mutate } = accept

  useEffect(() => {
    if (!token || started.current) return // once, even under StrictMode
    started.current = true
    mutate(token)
  }, [token, mutate])

  if (accept.isSuccess) {
    return (
      <AuthLayout title="You’re on the door team">
        <div role="status" className="flex gap-3">
          <CircleCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-success" />
          <p className="text-text-secondary">
            You can now scan tickets for{' '}
            <strong className="text-foreground">{accept.data.event_title}</strong>. Check-in opens
            12 hours before the event starts.
          </p>
        </div>
        <Link
          to={`/scan/${accept.data.event_id}`}
          className={buttonVariants({ size: 'lg', className: 'mt-6 w-full' })}
        >
          Open the scanner
        </Link>
        <p className="mt-4 text-sm text-muted-foreground">
          Tip: add the scanner to your home screen from your browser’s menu, so it opens like an app
          at the door.
        </p>
      </AuthLayout>
    )
  }

  if (!token || accept.isError) {
    const wrongAccount = accept.error instanceof ApiError && accept.error.status === 403
    return (
      <AuthLayout title="We couldn’t add you to the door team">
        <FormAlert
          message={
            token
              ? errorMessage(accept.error)
              : 'This link isn’t complete. Open the link from your email again.'
          }
        />
        {wrongAccount ? (
          <>
            <p className="mt-4 text-sm text-text-secondary">
              You’re logged in as {user?.email}. Log out, then log in or sign up with the address
              the invite was sent to and open the link again.
            </p>
            <Button
              size="lg"
              variant="secondary"
              className="mt-6 w-full"
              disabled={logout.isPending}
              onClick={() => logout.mutate()}
            >
              Log out
            </Button>
          </>
        ) : (
          <Link to="/" className={buttonVariants({ size: 'lg', className: 'mt-6 w-full' })}>
            Go to Pravesh
          </Link>
        )}
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Joining the door team">
      <p role="status" className="text-text-secondary">
        One moment…
      </p>
    </AuthLayout>
  )
}
