import { Link } from 'react-router'

import { FormAlert } from '@/components/auth/FormAlert'
import { OrganiserLayout } from '@/components/organiser/OrganiserLayout'
import { StatusChip } from '@/components/organiser/StatusChip'
import { buttonVariants } from '@/components/ui/button'
import { useEventList } from '@/hooks/useEvents'
import { formatEventDateTime } from '@/lib/datetime'
import { errorMessage } from '@/lib/errors'
import { CATEGORY_LABEL } from '@/lib/events'

const num = (n: number) => n.toLocaleString('en-IN')

export function EventsListPage() {
  const { data: events, isPending, error } = useEventList()

  return (
    <OrganiserLayout>
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-xl leading-[1.3] font-semibold">Your events</h1>
        <Link to="/organiser/events/new" className={buttonVariants()}>
          Create event
        </Link>
      </div>

      <div className="mt-6">
        <FormAlert message={errorMessage(error)} />
        {isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading your events…
          </p>
        ) : events && events.length === 0 ? (
          <section className="rounded-lg border border-border bg-card p-8">
            <h2 className="text-[17px] font-semibold">No events yet</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Create your first event, add ticket tiers, then publish it when it's ready.
            </p>
          </section>
        ) : events ? (
          <div className="overflow-x-auto rounded-lg border border-border bg-card">
            <table className="w-full min-w-[760px] text-[13px]">
              <thead>
                <tr className="border-b border-border text-left text-muted-foreground">
                  <th scope="col" className="h-10 px-4 font-medium">
                    Event
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    Date
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    City
                  </th>
                  <th scope="col" className="px-4 font-medium">
                    Status
                  </th>
                  <th scope="col" className="px-4 text-right font-medium">
                    Tiers
                  </th>
                  <th scope="col" className="px-4 text-right font-medium">
                    Tickets
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {events.map((event) => (
                  <tr
                    key={event.id}
                    className="hover:bg-raised/60 transition-colors duration-(--pv-color-duration)"
                  >
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/organiser/events/${event.id}`}
                        className="font-medium text-foreground hover:underline"
                      >
                        {event.title}
                      </Link>
                      <div className="text-muted-foreground">{CATEGORY_LABEL[event.category]}</div>
                    </td>
                    <td className="px-4 whitespace-nowrap text-text-secondary">
                      {formatEventDateTime(event.starts_at, event.timezone)}
                    </td>
                    <td className="px-4 text-text-secondary">{event.city || '—'}</td>
                    <td className="px-4">
                      <StatusChip status={event.status} />
                    </td>
                    <td className="px-4 text-right tabular-nums">{event.tier_count}</td>
                    <td className="px-4 text-right whitespace-nowrap tabular-nums">
                      {num(event.total_quantity)}
                      <span className="text-muted-foreground"> / {num(event.capacity)}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </OrganiserLayout>
  )
}
