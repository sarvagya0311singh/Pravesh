import { useState, type FormEvent } from 'react'

import { FormAlert } from '@/components/auth/FormAlert'
import { TextField } from '@/components/auth/TextField'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { ROLE_LABEL, type User } from '@/lib/auth'
import { errorMessage, fieldErrors } from '@/lib/errors'

/** Name (everyone) and organiser name (organisers and admins). The email is shown, not
 * editable. */
export function ProfileSection({ user }: { user: User }) {
  const { updateProfile } = useAuth()
  const canOrganise = user.role !== 'buyer'
  const [name, setName] = useState(user.name)
  const [organiserName, setOrganiserName] = useState(user.organiser_name ?? '')
  const [submitted, setSubmitted] = useState(false)
  const [saved, setSaved] = useState(false)

  const errors = {
    name: submitted && !name.trim() ? 'Enter your name.' : undefined,
    organiser_name:
      submitted && canOrganise && !organiserName.trim()
        ? 'Enter the name buyers will see.'
        : undefined,
  }
  const server = fieldErrors(updateProfile.error)
  const changed =
    name.trim() !== user.name || (canOrganise && organiserName.trim() !== user.organiser_name)

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    setSaved(false)
    if (!name.trim() || (canOrganise && !organiserName.trim())) return
    updateProfile.mutate(
      {
        name: name.trim(),
        ...(canOrganise ? { organiser_name: organiserName.trim() } : {}),
      },
      { onSuccess: () => setSaved(true) },
    )
  }

  return (
    <section
      aria-labelledby="profile-heading"
      className="rounded-lg border border-border bg-card p-6"
    >
      <div className="flex items-start justify-between gap-3">
        <h2 id="profile-heading" className="text-xl leading-[1.3] font-semibold">
          Your details
        </h2>
        <span className="bg-raised inline-flex h-7 shrink-0 items-center rounded-full border border-border px-3 text-[13px] font-medium text-text-secondary">
          {ROLE_LABEL[user.role]}
        </span>
      </div>
      <form noValidate onSubmit={onSubmit} className="mt-5 flex flex-col gap-4">
        <FormAlert
          message={Object.keys(server).length ? null : errorMessage(updateProfile.error)}
        />
        <TextField
          label="Name"
          name="name"
          autoComplete="name"
          value={name}
          maxLength={100}
          onChange={(e) => {
            setName(e.target.value)
            setSaved(false)
          }}
          error={errors.name ?? server.name}
        />
        {canOrganise && (
          <TextField
            label="Organiser name"
            name="organiser_name"
            autoComplete="organization"
            value={organiserName}
            maxLength={100}
            onChange={(e) => {
              setOrganiserName(e.target.value)
              setSaved(false)
            }}
            hint="Shown to buyers on your event pages."
            error={errors.organiser_name ?? server.organiser_name}
          />
        )}
        <div>
          <p className="text-[13px] leading-[1.3] font-medium text-text-secondary">Email</p>
          <p className="mt-1.5 break-all text-text-secondary">{user.email}</p>
          <p className="mt-1 text-sm text-muted-foreground">Your email address can't be changed.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="secondary" disabled={updateProfile.isPending || !changed}>
            {updateProfile.isPending ? 'Saving…' : 'Save details'}
          </Button>
          <p role="status" className="text-sm text-success">
            {saved && !changed ? 'Saved.' : ''}
          </p>
        </div>
      </form>
    </section>
  )
}
