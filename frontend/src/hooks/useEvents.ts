import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import * as api from '@/lib/events'

export const eventsKey = ['organiser', 'events'] as const
export const eventKey = (id: string) => ['organiser', 'event', id] as const

export function useEventList() {
  return useQuery({ queryKey: eventsKey, queryFn: ({ signal }) => api.listEvents(signal) })
}

export function useEvent(id: string) {
  return useQuery({ queryKey: eventKey(id), queryFn: ({ signal }) => api.getEvent(id, signal) })
}

/**
 * A mutation on one event. Every endpoint returns the full event, so the cache is replaced
 * with the server's answer (no refetch) and the list is marked stale.
 */
export function useEventMutation<V>(id: string, fn: (vars: V) => Promise<api.EventDetail>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: (event) => {
      queryClient.setQueryData(eventKey(id), event)
      void queryClient.invalidateQueries({ queryKey: eventsKey })
    },
  })
}
