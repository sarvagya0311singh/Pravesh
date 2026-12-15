import { useQuery } from '@tanstack/react-query'

import { Button } from '@/components/ui/button'
import { fetchHealth } from '@/lib/api'
import { cn } from '@/lib/utils'

type State = 'up' | 'down' | 'checking' | 'unknown'

const STATE_LABEL: Record<State, string> = {
  up: 'Up',
  down: 'Down',
  checking: 'Checking',
  unknown: 'Unknown',
}

function StatusRow({ name, state }: { name: string; state: State }) {
  return (
    <li className="flex items-center justify-between py-3">
      <span>{name}</span>
      <span
        className={cn(
          'flex items-center gap-2 text-sm',
          state === 'up' && 'text-success',
          state === 'down' && 'text-danger',
          (state === 'checking' || state === 'unknown') && 'text-muted-foreground',
        )}
      >
        <span aria-hidden className="size-2 rounded-full bg-current" />
        {STATE_LABEL[state]}
      </span>
    </li>
  )
}

/** Placeholder page for Milestone 1: shows whether the API, database and Redis are up. */
export function HealthPage() {
  const { data, isPending, isError, isFetching, refetch } = useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 10_000,
    retry: false,
  })

  const api: State = isPending ? 'checking' : isError ? 'down' : 'up'
  const part = (value: 'ok' | 'error' | undefined): State =>
    isPending ? 'checking' : isError || !value ? 'unknown' : value === 'ok' ? 'up' : 'down'
  const allUp = data?.status === 'ok' && !isError

  return (
    <main className="flex min-h-dvh items-center justify-center p-6">
      <section className="w-full max-w-sm rounded-xl bg-card p-6">
        <h1 className="font-display text-3xl">Pravesh</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {isPending ? 'Checking the system…' : allUp ? 'All systems up' : 'Something is down'}
        </p>
        <ul className="mt-6 divide-y divide-border">
          <StatusRow name="API" state={api} />
          <StatusRow name="Database" state={part(data?.db)} />
          <StatusRow name="Redis" state={part(data?.redis)} />
        </ul>
        <Button className="mt-6 w-full" disabled={isFetching} onClick={() => void refetch()}>
          {isFetching ? 'Checking…' : 'Check again'}
        </Button>
      </section>
    </main>
  )
}
