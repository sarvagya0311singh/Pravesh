import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import * as auth from '@/lib/auth'

export const ME_KEY = ['auth', 'me'] as const

/** Auth state from GET /api/auth/me, plus the actions that change it. */
export function useAuth() {
  const queryClient = useQueryClient()
  const me = useQuery({
    queryKey: ME_KEY,
    queryFn: ({ signal }) => auth.fetchMe(signal),
    staleTime: 5 * 60_000,
    retry: false,
  })

  const setUser = (user: auth.User | null) => queryClient.setQueryData(ME_KEY, user)

  const login = useMutation({ mutationFn: auth.login, onSuccess: setUser })
  const register = useMutation({ mutationFn: auth.register, onSuccess: setUser })
  const becomeOrganiser = useMutation({ mutationFn: auth.becomeOrganiser, onSuccess: setUser })
  const updateProfile = useMutation({ mutationFn: auth.updateProfile, onSuccess: setUser })
  const logout = useMutation({
    mutationFn: auth.logout,
    onSuccess: () => {
      setUser(null)
      // Drop anything cached for the old account.
      queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== 'auth' })
    },
  })

  return {
    user: me.data ?? null,
    isLoading: me.isPending,
    isError: me.isError,
    refetch: me.refetch,
    login,
    register,
    logout,
    becomeOrganiser,
    updateProfile,
  }
}

export function useProviders() {
  return useQuery({
    queryKey: ['auth', 'providers'],
    queryFn: ({ signal }) => auth.fetchProviders(signal),
    staleTime: Infinity,
    retry: false,
  })
}
