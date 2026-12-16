import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft } from 'lucide-react'
import { Link, useNavigate } from 'react-router'

import { EventDetailsForm } from '@/components/organiser/EventDetailsForm'
import { OrganiserLayout } from '@/components/organiser/OrganiserLayout'
import { eventKey, eventsKey } from '@/hooks/useEvents'
import { createEvent } from '@/lib/events'

export function NewEventPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const create = useMutation({
    mutationFn: createEvent,
    onSuccess: (event) => {
      queryClient.setQueryData(eventKey(event.id), event)
      void queryClient.invalidateQueries({ queryKey: eventsKey })
      navigate(`/organiser/events/${event.id}`, { replace: true })
    },
  })

  return (
    <OrganiserLayout>
      <Link
        to="/organiser"
        className="inline-flex min-h-11 items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ChevronLeft aria-hidden className="size-4" />
        All events
      </Link>
      <h1 className="mt-2 text-xl leading-[1.3] font-semibold">Create event</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Start with the basics. You'll add ticket tiers, a cover image and promo codes next.
      </p>
      <section className="mt-6 max-w-[880px] rounded-lg border border-border bg-card p-5">
        <EventDetailsForm
          onSubmit={(input) => create.mutate(input)}
          pending={create.isPending}
          error={create.error}
          submitLabel="Create draft"
        />
      </section>
    </OrganiserLayout>
  )
}
