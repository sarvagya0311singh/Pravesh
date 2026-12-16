import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'

import {
  getPublicEvent,
  getPublicFilters,
  listPublicEvents,
  type CatalogueQuery,
} from '@/lib/catalogue'

export function useCatalogue(query: CatalogueQuery) {
  return useInfiniteQuery({
    queryKey: ['catalogue', query],
    queryFn: ({ pageParam, signal }) => listPublicEvents(query, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  })
}

export function useCatalogueFilters() {
  return useQuery({
    queryKey: ['catalogue', 'filters'],
    queryFn: ({ signal }) => getPublicFilters(signal),
    staleTime: 5 * 60_000,
  })
}

export function usePublicEvent(slug: string) {
  return useQuery({
    queryKey: ['public-event', slug],
    queryFn: ({ signal }) => getPublicEvent(slug, signal),
    staleTime: 30_000,
    retry: false,
  })
}
