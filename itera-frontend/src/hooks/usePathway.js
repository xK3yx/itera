import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'

export const pathwayKey = (pid) => ['pathway', pid]

export function usePathway(pid) {
  return useQuery({
    queryKey: pathwayKey(pid),
    enabled: Boolean(pid),
    queryFn: ({ signal }) => api(`/api/pathways/${encodeURIComponent(pid)}`, { signal }),
    // The build stream keeps it current; a refetch in between could bring back fewer cards.
    refetchOnWindowFocus: false,
  })
}
