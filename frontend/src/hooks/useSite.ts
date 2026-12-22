import { useQuery } from '@tanstack/react-query'

import { getSite } from '@/lib/site'

/** True when the server runs as a labelled demo (D-077). False while loading or if the call
 * fails: the demo hints are extras, never something a page waits for. */
export function useDemoMode(): boolean {
  const { data } = useQuery({
    queryKey: ['site'],
    queryFn: ({ signal }) => getSite(signal),
    staleTime: Infinity,
    retry: 1,
  })
  return data?.demo_mode ?? false
}
