import { ChartColumn, ChevronLeft, ExternalLink, ScanLine } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { FormAlert } from '@/components/auth/FormAlert'
import { ChangeNoticeDialog } from '@/components/organiser/ChangeNoticeDialog'
import { ConfirmButton } from '@/components/organiser/ConfirmButton'
import { CoverSection } from '@/components/organiser/CoverSection'
import { EventDetailsForm } from '@/components/organiser/EventDetailsForm'
import { OrganiserLayout } from '@/components/organiser/OrganiserLayout'
import { PromoSection } from '@/components/organiser/PromoSection'
import { StaffSection } from '@/components/organiser/StaffSection'
import { StatusChip } from '@/components/organiser/StatusChip'
import { TiersSection } from '@/components/organiser/TiersSection'
import { buttonVariants } from '@/components/ui/button'
import { useEvent, useEventMutation } from '@/hooks/useEvents'
import { formatEventDateTime } from '@/lib/datetime'
import { ApiError } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import {
  cancelEvent,
  deleteEvent,
  previewEventChange,
  publishEvent,
  updateEvent,
  type ChangePreview,
  type EventDetail,
  type EventInput,
} from '@/lib/events'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

function BackLink() {
  return (
    <Link
      to="/organiser"
      className="inline-flex min-h-11 items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ChevronLeft aria-hidden className="size-4" />
      All events
    </Link>
  )
}

/** What still stops publishing (mirrors the API's rules, D-028). */
function publishChecklist(event: EventDetail): { label: string; done: boolean }[] {
  return [
    { label: 'Venue and city', done: Boolean(event.venue_name.trim() && event.city.trim()) },
    { label: 'Start time in the future', done: new Date(event.starts_at) > new Date() },
    { label: 'At least one ticket tier', done: event.tiers.length > 0 },
    { label: 'Cover image (recommended)', done: Boolean(event.cover_url) },
  ]
}

function Editor({ event }: { event: EventDetail }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const save = useEventMutation(event.id, (input: EventInput) => updateEvent(event.id, input))
  // A published event's date, time or place changing emails its ticket holders, so ask first.
  const [pendingChange, setPendingChange] = useState<{
    input: EventInput
    preview: ChangePreview
  } | null>(null)
  const preview = useMutation({
    mutationFn: (input: EventInput) => previewEventChange(event.id, input),
  })
  function submitDetails(input: EventInput) {
    if (event.status !== 'published') {
      save.mutate(input)
      return
    }
    preview.mutate(input, {
      onSuccess: (result) => {
        if (result.changes.length > 0 && result.recipients > 0) {
          setPendingChange({ input, preview: result })
        } else {
          save.mutate(input)
        }
      },
      // A validation problem: the save reports it next to the right field (D-076). Any other
      // failure (network, server) saves nothing; the organiser can try again.
      onError: (error) => {
        if (error instanceof ApiError && error.status === 422) save.mutate(input)
      },
    })
  }
  const publish = useEventMutation(event.id, () => publishEvent(event.id))
  const cancel = useEventMutation(event.id, () => cancelEvent(event.id))
  const remove = useMutation({
    mutationFn: () => deleteEvent(event.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['organiser', 'events'] })
      navigate('/organiser')
    },
  })
  const locked = event.status === 'cancelled'
  const actionError = errorMessage(publish.error ?? cancel.error ?? remove.error)
  const previewFailed =
    preview.isError && !(preview.error instanceof ApiError && preview.error.status === 422)
  const checklist = publishChecklist(event)

  return (
    <>
      <BackLink />
      <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl leading-[1.3] font-semibold">{event.title}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-muted-foreground">
            <StatusChip status={event.status} />
            <span>{formatEventDateTime(event.starts_at, event.timezone)}</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {event.status !== 'draft' && (
            <Link
              to={`/organiser/events/${event.id}/dashboard`}
              className={buttonVariants({ variant: 'ghost' })}
            >
              <ChartColumn aria-hidden />
              Dashboard
            </Link>
          )}
          {event.status === 'published' && (
            <Link to={`/scan/${event.id}`} className={buttonVariants({ variant: 'ghost' })}>
              <ScanLine aria-hidden />
              Open scanner
            </Link>
          )}
          <a
            href={`/e/${event.slug}`}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ variant: 'ghost' })}
          >
            <ExternalLink aria-hidden />
            Preview
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
          {event.status === 'draft' && (
            <>
              <ConfirmButton
                variant="ghost"
                title={`Delete “${event.title}”?`}
                description="The draft, its tiers and promo codes are removed for good."
                confirmLabel="Delete draft"
                destructive
                disabled={remove.isPending}
                onConfirm={() => remove.mutate()}
              >
                Delete draft
              </ConfirmButton>
              <ConfirmButton
                title={`Publish “${event.title}”?`}
                description="It becomes visible to buyers. You can still edit details and add tiers afterwards."
                confirmLabel="Publish event"
                disabled={publish.isPending}
                onConfirm={() => publish.mutate(undefined)}
              >
                {publish.isPending ? 'Publishing…' : 'Publish event'}
              </ConfirmButton>
            </>
          )}
          {event.status === 'published' && (
            <ConfirmButton
              variant="destructive"
              title={`Cancel “${event.title}”?`}
              description={
                <>
                  You can't undo this. Buyers see that it's cancelled, every ticket stops working at
                  the door, and{' '}
                  <strong className="text-foreground">everyone who paid gets a full refund</strong>{' '}
                  and an email saying the event was cancelled. Follow the refunds on the dashboard.
                </>
              }
              confirmLabel="Cancel event"
              destructive
              disabled={cancel.isPending}
              onConfirm={() => cancel.mutate(undefined)}
            >
              Cancel event
            </ConfirmButton>
          )}
        </div>
      </div>

      <div className="mt-4 flex flex-col gap-3">
        <FormAlert message={actionError} />
        {locked && <FormAlert message="This event is cancelled, so it can't be changed." />}
      </div>

      <div className="mt-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex flex-col gap-6">
          <section className="rounded-lg border border-border bg-card p-5">
            <h2 className="mb-4 text-[17px] font-semibold">Details</h2>
            {previewFailed && (
              <div className="mb-4">
                <FormAlert message="We couldn’t check who would be emailed about this change, so nothing was saved. Check your connection and try again." />
              </div>
            )}
            <EventDetailsForm
              key={event.updated_at}
              event={event}
              onSubmit={submitDetails}
              pending={save.isPending || preview.isPending}
              error={save.error}
              submitLabel="Save details"
              // Gold is for the one primary action per view: Publish while it's a draft.
              submitVariant={event.status === 'draft' ? 'outline' : 'default'}
              disabled={locked}
            />
          </section>
          <ChangeNoticeDialog
            preview={pendingChange?.preview ?? null}
            onCancel={() => setPendingChange(null)}
            onConfirm={() => {
              if (pendingChange) save.mutate(pendingChange.input)
              setPendingChange(null)
            }}
          />
          <TiersSection event={event} disabled={locked} />
          <PromoSection event={event} disabled={locked} />
        </div>
        <aside className="flex flex-col gap-6">
          <CoverSection event={event} disabled={locked} />
          {event.status !== 'draft' && <StaffSection event={event} disabled={locked} />}
          {event.status === 'draft' && (
            <section className="rounded-lg border border-border bg-card p-5">
              <h2 className="text-[17px] font-semibold">Before you publish</h2>
              <ul className="mt-3 flex flex-col gap-2 text-[13px]">
                {checklist.map((item) => (
                  <li key={item.label} className="flex items-center gap-2">
                    <span
                      aria-hidden
                      className={
                        item.done
                          ? 'size-1.5 rounded-full bg-success'
                          : 'size-1.5 rounded-full bg-muted-foreground'
                      }
                    />
                    <span className={item.done ? 'text-foreground' : 'text-muted-foreground'}>
                      {item.label}
                      <span className="sr-only">{item.done ? ': done' : ': to do'}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </aside>
      </div>
    </>
  )
}

export function EventEditorPage() {
  const { eventId = '' } = useParams()
  const { data: event, isPending, error, refetch } = useEvent(eventId)
  return (
    <OrganiserLayout>
      {event ? (
        <Editor event={event} />
      ) : isPending ? (
        <p role="status" className="text-sm text-muted-foreground">
          Loading the event…
        </p>
      ) : (
        <>
          <BackLink />
          <LoadError
            quiet
            className="mt-4"
            title="We couldn't load this event"
            error={error}
            onRetry={() => refetch()}
          />
        </>
      )}
    </OrganiserLayout>
  )
}
