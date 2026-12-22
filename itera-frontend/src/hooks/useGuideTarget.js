// The pathway and step the guide would talk about: only on a card of a ready pathway you own, with a model.
import { useQuery } from '@tanstack/react-query'
import { useMatch } from 'react-router-dom'
import { api } from '../lib/api'
import useAuthStore from '../store/authStore'
import { usePathway } from './usePathway'

export function useGuideTarget() {
  const onStep = useMatch('/p/:pid/step/:n')
  const onPathway = useMatch('/p/:pid')
  const pid = (onStep ?? onPathway)?.params.pid
  const signedIn = useAuthStore((s) => Boolean(s.token))
  const { data } = usePathway(pid)
  const owned = Boolean(pid && signedIn && data?.owned_by_me && data.status === 'ready')
  const available = useQuery({
    queryKey: ['guide', 'available'],
    queryFn: ({ signal }) => api('/api/guide/available', { signal }),
    enabled: owned,
  })
  if (!owned || !available.data?.available) return null
  const step = data.steps.find((s) => String(s.position) === onStep?.params.n) ?? data.steps[0]
  return { pid, step }
}
