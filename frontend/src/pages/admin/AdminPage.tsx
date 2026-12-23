import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useDeferredValue, useId, useState, type ReactNode } from 'react'
import { Link } from 'react-router'

import { LoadError } from '@/components/feedback/LoadError'
import { ConfirmButton } from '@/components/organiser/ConfirmButton'
import { OrganiserLayout } from '@/components/organiser/OrganiserLayout'
import { StatusChip } from '@/components/organiser/StatusChip'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import {
  EMAIL_KIND_LABEL,
  getAttention,
  listAllEvents,
  searchUsers,
  setSuspended,
  type AdminUser,
} from '@/lib/admin'
import { formatEventDateTime } from '@/lib/datetime'
import { errorMessage } from '@/lib/errors'
import { formatRupees } from '@/lib/money'

const IST = 'Asia/Kolkata'

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="rounded-lg border border-border bg-card">
      <h2 className="flex min-h-12 items-center border-b border-border px-4 text-[15px] font-semibold">
        {title}
      </h2>
      <div className="p-4">{children}</div>
    </section>
  )
}

function UserRow({ u, me }: { u: AdminUser; me: string | undefined }) {
  const queryClient = useQueryClient()
  const change = useMutation({
    mutationFn: (suspend: boolean) => setSuspended(u.id, suspend),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['admin', 'users'] }),
  })
  return (
    <tr>
      <td className="h-12 py-2">
        <div className="font-medium">{u.name}</div>
        <div className="text-muted-foreground">{u.email}</div>
      </td>
      <td className="capitalize">{u.role}</td>
      <td>
        <span
          className={`inline-flex items-center gap-1.5 font-medium ${u.is_active ? 'text-success' : 'text-danger'}`}
        >
          <span aria-hidden className="size-1.5 rounded-full bg-current" />
          {u.is_active ? 'Active' : 'Suspended'}
        </span>
      </td>
      <td className="py-1.5 text-right">
        {u.id === me ? (
          <span className="text-muted-foreground">You</span>
        ) : u.is_active ? (
          <ConfirmButton
            size="sm"
            variant="destructive"
            destructive
            title={`Suspend ${u.name}?`}
            description="They're logged out everywhere at once and can't log in until you reactivate the account."
            confirmLabel="Suspend"
            disabled={change.isPending}
            onConfirm={() => change.mutate(true)}
          >
            Suspend <span className="sr-only">{u.email}</span>
          </ConfirmButton>
        ) : (
          <Button
            size="sm"
            variant="ghost"
            disabled={change.isPending}
            onClick={() => change.mutate(false)}
          >
            Reactivate <span className="sr-only">{u.email}</span>
          </Button>
        )}
        {change.error && <p className="mt-1 text-danger">{errorMessage(change.error)}</p>}
      </td>
    </tr>
  )
}

function Users() {
  const { user } = useAuth()
  const searchId = useId()
  const [q, setQ] = useState('')
  const search = useDeferredValue(q.trim())
  const { data, error, refetch } = useQuery({
    queryKey: ['admin', 'users', search],
    queryFn: ({ signal }) => searchUsers(search, signal),
  })
  return (
    <Section title="Users">
      <label htmlFor={searchId} className="block text-[13px] font-medium text-text-secondary">
        Search by email or name
      </label>
      <input
        id={searchId}
        type="search"
        value={q}
        maxLength={100}
        onChange={(e) => setQ(e.target.value)}
        className="bg-raised mt-1.5 h-11 w-full max-w-sm rounded-md border border-border px-3 text-sm outline-none focus-visible:border-gold focus-visible:ring-3 focus-visible:ring-gold/30 lg:h-10"
      />
      {!data && error && (
        <LoadError
          quiet
          className="mt-3"
          title="We couldn't load the users"
          error={error}
          onRetry={() => refetch()}
        />
      )}
      {/* Scrolls sideways on a phone instead of pushing the page wider. */}
      <div className="relative mt-3 overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="border-b border-border text-left text-muted-foreground">
              <th scope="col" className="h-10 font-medium">
                User
              </th>
              <th scope="col" className="font-medium">
                Role
              </th>
              <th scope="col" className="font-medium">
                Status
              </th>
              <th scope="col">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.items.map((u) => (
              <UserRow key={u.id} u={u} me={user?.id} />
            ))}
          </tbody>
        </table>
      </div>
      {data && data.items.length === 0 && (
        <p className="mt-3 text-sm text-muted-foreground">No users match.</p>
      )}
    </Section>
  )
}

function Attention() {
  const { data, error, refetch } = useQuery({
    queryKey: ['admin', 'attention'],
    queryFn: ({ signal }) => getAttention(signal),
  })
  if (!data && error) {
    return (
      <Section title="Needs attention">
        <LoadError
          quiet
          title="We couldn't check what needs attention"
          error={error}
          onRetry={() => refetch()}
        />
      </Section>
    )
  }
  if (!data) return null
  const empty =
    data.payment_reviews.length + data.failed_refunds.length + data.failed_emails.length === 0
  return (
    <Section title="Needs attention">
      {empty ? (
        <p className="text-sm text-muted-foreground">Nothing needs attention right now.</p>
      ) : (
        <div className="flex flex-col gap-5 text-[13px]">
          {data.payment_reviews.length > 0 && (
            <div>
              <h3 className="font-medium text-text-secondary">
                Payments held for review ({data.payment_reviews.length})
              </h3>
              <ul className="mt-1 divide-y divide-border">
                {data.payment_reviews.map((r) => (
                  <li key={r.payment_id} className="py-2">
                    <span className="font-medium">{r.razorpay_payment_id}</span> · order{' '}
                    {r.order_ref} · {r.event_title} ·{' '}
                    <span className="tabular-nums">
                      {r.currency === 'INR'
                        ? formatRupees(r.amount_paise)
                        : `${r.amount_paise} ${r.currency}`}
                    </span>
                    <div className="text-urgency">{r.review_note}</div>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data.failed_refunds.length > 0 && (
            <div>
              <h3 className="font-medium text-text-secondary">
                Failed refunds ({data.failed_refunds.length})
              </h3>
              <ul className="mt-1 divide-y divide-border">
                {data.failed_refunds.map((f) => (
                  <li key={f.payment_id} className="flex justify-between gap-3 py-2">
                    <span>
                      Order {f.order_ref} · {f.buyer_name} ·{' '}
                      <span className="tabular-nums">{formatRupees(f.amount_paise)}</span> ·{' '}
                      {f.event_title}
                    </span>
                    <Link
                      to={`/organiser/events/${f.event_id}/dashboard`}
                      className="text-gold-text hover:underline"
                    >
                      Open dashboard to retry
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data.failed_emails.length > 0 && (
            <div>
              <h3 className="font-medium text-text-secondary">
                Emails that failed ({data.failed_emails.length})
              </h3>
              <ul className="mt-1 divide-y divide-border">
                {data.failed_emails.map((e) => (
                  <li key={e.id} className="py-2">
                    <span className="font-medium">{EMAIL_KIND_LABEL[e.kind] ?? e.kind}</span> ·{' '}
                    {formatEventDateTime(e.created_at, IST)} · {e.attempts}{' '}
                    {e.attempts === 1 ? 'try' : 'tries'}
                    {e.last_error && <div className="text-muted-foreground">{e.last_error}</div>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Section>
  )
}

function Events() {
  const { data, error, refetch } = useQuery({
    queryKey: ['admin', 'events'],
    queryFn: ({ signal }) => listAllEvents(signal),
  })
  return (
    <Section title="All events">
      {!data && error && (
        <LoadError
          quiet
          title="We couldn't load the events"
          error={error}
          onRetry={() => refetch()}
        />
      )}
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[640px] text-[13px]">
          <thead>
            <tr className="border-b border-border text-left text-muted-foreground">
              <th scope="col" className="h-10 font-medium">
                Event
              </th>
              <th scope="col" className="font-medium">
                Organiser
              </th>
              <th scope="col" className="font-medium">
                Date
              </th>
              <th scope="col" className="font-medium">
                Status
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.items.map((e) => (
              <tr key={e.id}>
                <td className="h-10">
                  <Link
                    to={`/organiser/events/${e.id}/dashboard`}
                    className="font-medium hover:underline"
                  >
                    {e.title}
                  </Link>
                  <span className="text-muted-foreground"> · {e.city || '—'}</span>
                </td>
                <td>{e.organiser_name}</td>
                <td className="whitespace-nowrap text-text-secondary">
                  {formatEventDateTime(e.starts_at, e.timezone)}
                </td>
                <td>
                  <StatusChip status={e.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  )
}

/** /admin (D-063): find and suspend users, see every event, and what needs attention. */
export function AdminPage() {
  useDocumentTitle('Admin')
  return (
    <OrganiserLayout>
      <h1 className="text-xl leading-[1.3] font-semibold">Admin</h1>
      <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Attention />
        <Users />
      </div>
      <div className="mt-4">
        <Events />
      </div>
    </OrganiserLayout>
  )
}
