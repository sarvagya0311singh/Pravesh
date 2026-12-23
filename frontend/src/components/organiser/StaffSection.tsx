import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { LoadError } from '@/components/feedback/LoadError'
import { FormAlert } from '@/components/auth/FormAlert'
import { InputField } from '@/components/form/Field'
import { ConfirmButton } from '@/components/organiser/ConfirmButton'
import { Button } from '@/components/ui/button'
import { cancelStaffInvite, fetchStaff, inviteStaff, removeStaff } from '@/lib/checkin'
import { formatDay } from '@/lib/datetime'
import { errorMessage, fieldErrors } from '@/lib/errors'
import type { EventDetail } from '@/lib/events'

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/**
 * "Check-in staff" in the event editor (D-054): invite door staff by email, see who has
 * joined and which invites are pending, and remove either. Staff get the scanner for this
 * event and nothing else.
 */
export function StaffSection({ event, disabled }: { event: EventDetail; disabled?: boolean }) {
  const queryClient = useQueryClient()
  const key = ['organiser', 'events', event.id, 'staff']
  const { data, error, refetch } = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => fetchStaff(event.id, signal),
  })
  const refresh = () => queryClient.invalidateQueries({ queryKey: key })

  const [email, setEmail] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [sentTo, setSentTo] = useState<string | null>(null)
  const invite = useMutation({
    mutationFn: (address: string) => inviteStaff(event.id, address),
    onSuccess: (created) => {
      setSentTo(created.email)
      setEmail('')
      setSubmitted(false)
      void refresh()
    },
  })
  const remove = useMutation({
    mutationFn: (userId: string) => removeStaff(event.id, userId),
    onSuccess: refresh,
  })
  const cancel = useMutation({
    mutationFn: (inviteId: string) => cancelStaffInvite(event.id, inviteId),
    onSuccess: refresh,
  })

  const trimmed = email.trim()
  const localError = submitted && !EMAIL.test(trimmed) ? 'Enter an email address.' : undefined
  const serverField = fieldErrors(invite.error).email

  function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    setSentTo(null)
    if (!EMAIL.test(trimmed)) return
    invite.mutate(trimmed)
  }

  return (
    <section
      aria-labelledby="staff-heading"
      className="rounded-lg border border-border bg-card p-5"
    >
      <h2 id="staff-heading" className="text-[17px] font-semibold">
        Check-in staff
      </h2>
      <p className="mt-1 text-[13px] text-muted-foreground">
        People you invite can scan tickets for this event on their phone, and nothing else. The link
        in the email works for 7 days.
      </p>

      <form noValidate onSubmit={submit} aria-label="Invite check-in staff" className="mt-4">
        <InputField
          label="Email address"
          type="email"
          autoComplete="off"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={localError ?? serverField}
          disabled={disabled}
        />
        <Button
          type="submit"
          variant="outline"
          className="mt-3 w-full"
          disabled={disabled || invite.isPending}
        >
          {invite.isPending ? 'Sending…' : 'Send invite'}
        </Button>
      </form>
      <div className="mt-3 flex flex-col gap-2">
        {sentTo && (
          <p role="status" className="text-[13px] text-success">
            Invite sent to {sentTo}.
          </p>
        )}
        <FormAlert
          message={serverField ? null : errorMessage(invite.error ?? remove.error ?? cancel.error)}
        />
      </div>

      {!data && error && (
        <LoadError
          quiet
          className="mt-5"
          title="We couldn't load the door team"
          error={error}
          onRetry={() => refetch()}
        />
      )}

      {data && data.staff.length > 0 && (
        <>
          <h3 className="mt-5 text-[13px] font-medium text-muted-foreground">On the door team</h3>
          <ul aria-label="Check-in staff" className="mt-1 divide-y divide-border">
            {data.staff.map((member) => (
              <li key={member.user_id} className="flex items-center justify-between gap-2 py-2">
                <span className="min-w-0 text-[13px]">
                  <span className="block truncate font-medium">{member.name}</span>
                  <span className="block truncate text-muted-foreground">{member.email}</span>
                </span>
                <ConfirmButton
                  variant="ghost"
                  title={`Remove ${member.name}?`}
                  description="They can’t scan tickets for this event any more. You can invite them again later."
                  confirmLabel="Remove"
                  destructive
                  disabled={remove.isPending}
                  onConfirm={() => remove.mutate(member.user_id)}
                >
                  Remove
                </ConfirmButton>
              </li>
            ))}
          </ul>
        </>
      )}

      {data && data.invites.length > 0 && (
        <>
          <h3 className="mt-5 text-[13px] font-medium text-muted-foreground">Pending invites</h3>
          <ul aria-label="Pending invites" className="mt-1 divide-y divide-border">
            {data.invites.map((pending) => (
              <li key={pending.id} className="flex items-center justify-between gap-2 py-2">
                <span className="min-w-0 text-[13px]">
                  <span className="block truncate font-medium">{pending.email}</span>
                  <span
                    className={
                      pending.expired ? 'block text-danger' : 'block text-muted-foreground'
                    }
                  >
                    {pending.expired
                      ? 'Expired: send a new invite'
                      : `Expires ${formatDay(pending.expires_at, event.timezone)}`}
                  </span>
                </span>
                <Button
                  variant="ghost"
                  disabled={cancel.isPending}
                  onClick={() => cancel.mutate(pending.id)}
                >
                  Cancel invite
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
