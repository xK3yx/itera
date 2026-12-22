// One pathway's conversation with the guide: what was said before, and the reply now arriving.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../lib/api'
import { sse } from '../lib/sse'

const DROPPED = "The connection dropped, so this reply wasn't saved. Ask again."

export function useGuide(pid) {
  const queryClient = useQueryClient()
  const path = `/api/guide/pathways/${encodeURIComponent(pid)}`
  const queryKey = ['guide', 'conversation', pid]
  const conversation = useQuery({
    queryKey,
    queryFn: ({ signal }) => api(path, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  })
  const [pending, setPending] = useState(null) // { question, reply } while one is on its way
  const [error, setError] = useState(null)
  const controller = useRef(null)
  useEffect(() => () => controller.current?.abort(), [])

  // Resolves to false when the question wasn't kept and should go back in the box.
  async function send(question, includeNotes, stepId) {
    const { signal } = (controller.current = new AbortController())
    const asked = { role: 'user', content: question }
    // The API reuses a question whose reply was lost, so it isn't listed twice.
    const add = (...messages) =>
      queryClient.setQueryData(queryKey, (old = []) => {
        const last = old.at(-1)
        const repeat = last?.role === 'user' && last.content === question
        return [...old, ...(repeat ? messages.slice(1) : messages)]
      })
    let reply = ''
    setError(null)
    setPending({ question, reply })
    try {
      for await (const event of sse(path, { method: 'POST', body: { message: question, include_notes: includeNotes, step_id: stepId }, signal })) {
        if (event.type === 'token') {
          reply += event.text
          setPending({ question, reply })
        } else if (event.type === 'done') {
          add(asked, { role: 'assistant', content: reply, links: event.links, books: event.books })
          return true
        } else if (event.type === 'error') {
          add(asked)
          setError(event.message)
          return true
        }
      }
      setError(DROPPED)
      return false
    } catch (failed) {
      if (signal.aborted) return true
      setError(failed instanceof ApiError ? failed.message : DROPPED)
      return false
    } finally {
      setPending(null)
    }
  }

  return { conversation, pending, error, send }
}
