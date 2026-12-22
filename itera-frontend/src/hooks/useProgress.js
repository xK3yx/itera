import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { endOfToday } from '../lib/dates'
import useAuthStore from '../store/authStore'

// What is due by the end of the learner's day.
export function useDueCount() {
  const token = useAuthStore((s) => s.token)
  const { data } = useQuery({
    queryKey: ['review', 'count'],
    queryFn: ({ signal }) => api(`/api/progress/review/due?limit=1&by=${encodeURIComponent(endOfToday())}`, { signal }),
    enabled: Boolean(token),
  })
  return token ? (data?.total_due ?? 0) : 0
}
