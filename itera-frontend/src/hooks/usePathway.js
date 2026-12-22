import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'

export const pathwayKey = (pid) => ['pathway', pid]

export const pathwayQuery = (pid) => ({
  queryKey: pathwayKey(pid),
  queryFn: ({ signal }) => api(`/api/pathways/${encodeURIComponent(pid)}`, { signal }),
  enabled: Boolean(pid),
  // The build stream keeps it current; a refetch in between could bring back fewer cards.
  refetchOnWindowFocus: false,
})

export const usePathway = (pid) => useQuery(pathwayQuery(pid))
