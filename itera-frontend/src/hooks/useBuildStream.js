// Follows a pathway being built, writing what arrives into the query cache.
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { sse } from '../lib/sse'
import { pathwayKey } from './usePathway'

const RECONNECTS = 5
const WAIT_MS = 2000

// By position, so a reconnect that replays the saved steps adds nothing twice.
const withStep = (pathway, step) => ({
  ...pathway,
  steps: [...pathway.steps.filter((s) => s.position !== step.position), step].sort((a, b) => a.position - b.position),
})

const withBooks = (pathway, { books, step_books }) => ({
  ...pathway,
  books,
  books_pending: false,
  steps: pathway.steps.map((s) => (step_books[s.position] ? { ...s, book: step_books[s.position] } : s)),
})

const UPDATES = {
  step: (pathway, event) => withStep(pathway, event.step),
  books: withBooks,
  failed: (pathway, event) => ({ ...pathway, status: 'failed', error: event.error, steps: [] }),
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// Returns true once it has given up.
export function useBuildStream(pid, enabled) {
  const queryClient = useQueryClient()
  const [lost, setLost] = useState(null)

  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    const { signal } = controller
    const queryKey = pathwayKey(pid)
    const refetch = () => queryClient.invalidateQueries({ queryKey })

    async function follow() {
      for (let attempt = 0; attempt <= RECONNECTS; attempt++) {
        if (attempt) {
          await refetch()
          await wait(WAIT_MS)
        }
        if (signal.aborted) return
        try {
          for await (const event of sse(`/api/pathways/${encodeURIComponent(pid)}/stream`, { signal })) {
            if (signal.aborted) return
            if (event.type === 'done') return refetch()
            const update = UPDATES[event.type]
            if (update) queryClient.setQueryData(queryKey, (pathway) => pathway && update(pathway, event))
            if (event.type === 'failed') return
          }
        } catch {
          // A dropped connection; go round again.
        }
      }
      if (!signal.aborted) setLost(pid)
    }

    follow()
    return () => controller.abort()
  }, [pid, enabled, queryClient])

  return lost === pid
}
