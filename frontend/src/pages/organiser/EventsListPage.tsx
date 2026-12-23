import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { OrganiserLayout } from '@/components/organiser/OrganiserLayout'
import { RowCard, RowCards } from '@/components/organiser/RowCards'
import { StatusChip } from '@/components/organiser/StatusChip'
import { buttonVariants } from '@/components/ui/button'
import { useWideLayout } from '@/hooks/useMediaQuery'
import { useEventList } from '@/hooks/useEvents'
import { formatEventDateTime } from '@/lib/datetime'
import { getOverview } from '@/lib/dashboard'
import { CATEGORY_LABEL } from '@/lib/events'
import { formatRupees } from '@/lib/money'

const num = (n: number) => n.toLocaleString('en-IN')

export function EventsListPage() {
  const list = useEventList()
  const wide = useWideLayout()
  const { data: events, isPending } = list
  // Sold / capacity and net revenue come from the overview endpoint (server-side sums, D-059).
  const overview = useQuery({
    queryKey: ['organiser', 'overview'],
    queryFn: ({ signal }) => getOverview(signal),
  })
  const numbers = new Map(overview.data?.events.map((e) => [e.id, e]))
  const upcoming = overview.data?.upcoming

  return (
    <OrganiserLayout>
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-xl leading-[1.3] font-semibold">Your events</h1>
        <Link to="/organiser/events/new" className={buttonVariants()}>
          Create event
        </Link>
      </div>

      {upcoming && upcoming.events > 0 && (
        <section
          aria-label="Upcoming events"
          className="mt-6 flex flex-wrap gap-x-10 gap-y-3 rounded-lg border border-border bg-card px-4 py-3"
        >
          <dl className="contents">
            <div>
              <dt className="text-[13px] text-muted-foreground">Upcoming events</dt>
              <dd className="text-lg font-semibold tabular-nums">{num(upcoming.events)}</dd>
            </div>
            <div>
              <dt className="text-[13px] text-muted-foreground">Tickets sold</dt>
              <dd className="text-lg font-semibold tabular-nums">
                {num(upcoming.sold)}
                <span className="text-muted-foreground"> / {num(upcoming.capacity)}</span>
              </dd>
            </div>
            <div>
              <dt className="text-[13px] text-muted-foreground">Net revenue</dt>
              <dd className="text-lg font-semibold tabular-nums">
                {formatRupees(upcoming.net_paise)}
              </dd>
            </div>
          </dl>
        </section>
      )}

      {/* The sales numbers are a section of their own: the list still works without them. */}
      {events && events.length > 0 && overview.isError && !overview.data && (
        <LoadError
          quiet
          className="mt-6"
          title="We couldn't load your sales numbers"
          error={overview.error}
          onRetry={() => overview.refetch()}
        />
      )}

      <div className="mt-6">
        {!events && list.isError ? (
          <LoadError
            quiet
            title="We couldn't load your events"
            error={list.error}
            onRetry={() => list.refetch()}
          />
        ) : isPending ? (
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
        ) : events && !wide ? (
          <RowCards framed label="Your events">
            {events.map((event) => {
              const n = numbers.get(event.id)
              return (
                <RowCard
                  key={event.id}
                  title={
                    <Link
                      to={`/organiser/events/${event.id}`}
                      className="inline-flex min-h-11 items-center text-foreground hover:underline"
                    >
                      {event.title}
                    </Link>
                  }
                  subtitle={CATEGORY_LABEL[event.category]}
                  status={<StatusChip status={event.status} />}
                  fields={[
                    {
                      label: 'Date',
                      value: formatEventDateTime(event.starts_at, event.timezone),
                    },
                    { label: 'City', value: event.city || '—' },
                    {
                      label: 'Sold',
                      value: n ? (
                        <>
                          {num(n.sold)}
                          <span className="text-muted-foreground"> / {num(n.capacity)}</span>
                        </>
                      ) : (
                        '—'
                      ),
                    },
                    { label: 'Net revenue', value: n ? formatRupees(n.net_paise) : '—' },
                  ]}
                  actions={
                    event.status !== 'draft' && (
                      <Link
                        to={`/organiser/events/${event.id}/dashboard`}
                        className={buttonVariants({ variant: 'outline' })}
                      >
                        Dashboard <span className="sr-only">for {event.title}</span>
                      </Link>
                    )
                  }
                />
              )
            })}
          </RowCards>
        ) : events ? (
          <div className="relative overflow-x-auto rounded-lg border border-border bg-card">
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
                    Sold
                  </th>
                  <th scope="col" className="px-4 text-right font-medium">
                    Net revenue
                  </th>
                  <th scope="col" className="px-4">
                    <span className="sr-only">Pages</span>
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
                    <td className="px-4 text-right whitespace-nowrap tabular-nums">
                      {numbers.has(event.id) ? (
                        <>
                          {num(numbers.get(event.id)!.sold)}
                          <span className="text-muted-foreground">
                            {' '}
                            / {num(numbers.get(event.id)!.capacity)}
                          </span>
                        </>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-4 text-right whitespace-nowrap tabular-nums">
                      {numbers.has(event.id) ? formatRupees(numbers.get(event.id)!.net_paise) : '—'}
                    </td>
                    <td className="px-4 text-right whitespace-nowrap">
                      {event.status !== 'draft' && (
                        <Link
                          to={`/organiser/events/${event.id}/dashboard`}
                          className="text-gold-text hover:underline"
                        >
                          Dashboard <span className="sr-only">for {event.title}</span>
                        </Link>
                      )}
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
