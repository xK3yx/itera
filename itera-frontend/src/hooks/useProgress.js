import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../lib/api'
import { endOfToday } from '../lib/dates'
import { read, write } from '../lib/storage'
import useAuthStore from '../store/authStore'
import { pathwayKey } from './usePathway'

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

// The review box beside a pathway: what is due today and how full each box is.
export function useReview() {
  const token = useAuthStore((s) => s.token)
  return useQuery({
    queryKey: ['review', 'due'],
    queryFn: ({ signal }) => api(`/api/progress/review/due?limit=5&by=${encodeURIComponent(endOfToday())}`, { signal }),
    enabled: Boolean(token),
  })
}

export function useReviewSwitch(pid) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (on) => api(`/api/progress/pathways/${encodeURIComponent(pid)}`, { method: 'PATCH', body: { review_enabled: on } }),
    onSuccess: ({ review_enabled }) => {
      queryClient.setQueryData(pathwayKey(pid), (p) => p && { ...p, review_enabled, progress: { ...p.progress, review_enabled } })
      queryClient.invalidateQueries({ queryKey: ['review'] })
    },
  })
}

// The ticked problem sets of one step: on the server for the owner, on this device for anyone else.
export function useTicks(pathway, step) {
  const queryClient = useQueryClient()
  const pid = pathway.id
  const owner = pathway.owned_by_me
  const [local, setLocal] = useState(() => read('itera-checks', {})[pid]?.[step.id] ?? [])

  const setSaved = (done) =>
    queryClient.setQueryData(pathwayKey(pid), (p) => {
      const steps = { ...p.progress.steps, [step.id]: { ...p.progress.steps[step.id], checks: done } }
      return { ...p, progress: { ...p.progress, steps } }
    })

  const save = useMutation({
    scope: { id: `checks-${step.id}` }, // one at a time, so the last tick wins
    mutationFn: ({ done }) =>
      api(`/api/progress/pathways/${encodeURIComponent(pid)}/steps/${step.id}/checks`, { method: 'PUT', body: { done } }),
    onError: (_, { before }) => {
      setSaved(before)
      queryClient.invalidateQueries({ queryKey: pathwayKey(pid) })
    },
  })

  const done = owner ? (pathway.progress.steps[step.id]?.checks ?? []) : local

  const toggle = (number) => {
    const next = done.includes(number) ? done.filter((n) => n !== number) : [...done, number].sort((a, b) => a - b)
    if (owner) {
      setSaved(next)
      save.mutate({ done: next, before: done })
    } else {
      setLocal(next)
      const all = read('itera-checks', {})
      write('itera-checks', { ...all, [pid]: { ...all[pid], [step.id]: next } })
    }
  }

  return { done, toggle, error: save.error }
}
