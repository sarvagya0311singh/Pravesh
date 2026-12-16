import { useMutation } from '@tanstack/react-query'
import { MailWarning } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { resendVerification, type User } from '@/lib/auth'
import { errorMessage } from '@/lib/errors'

/** On /account while the email isn't verified (D-051): what to do, and a resend button. */
export function VerifyEmailNotice({ user }: { user: User }) {
  const resend = useMutation({ mutationFn: resendVerification })
  return (
    <section
      aria-labelledby="verify-heading"
      className="flex gap-3 rounded-lg border border-border bg-card p-5"
    >
      <MailWarning aria-hidden className="mt-0.5 size-5 shrink-0 text-text-secondary" />
      <div className="min-w-0 flex-1">
        <h2 id="verify-heading" className="leading-[1.35] font-semibold">
          Verify your email
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">
          We sent a link to <span className="break-all text-text-secondary">{user.email}</span>.
          Open it to confirm this is your address, so we can always reach you about your tickets.
        </p>
        <div aria-live="polite">
          {resend.isSuccess ? (
            <p className="mt-3 text-sm text-success">{resend.data.message}</p>
          ) : resend.isError ? (
            <p role="alert" className="mt-3 text-sm text-danger">
              {errorMessage(resend.error)}
            </p>
          ) : null}
        </div>
        {!resend.isSuccess && (
          <Button
            variant="secondary"
            className="mt-4"
            disabled={resend.isPending}
            onClick={() => resend.mutate()}
          >
            {resend.isPending ? 'Sending…' : 'Send a new link'}
          </Button>
        )}
      </div>
    </section>
  )
}
