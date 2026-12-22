// Every recall, newest first, under the months of the learner's own time zone.
import { useTitle } from '../../hooks/useTitle'
import { shownTitle } from '../../lib/stepTitle'
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { dateLabel, monthLabel } from '../../lib/dates'
import useAuthStore from '../../store/authStore'
import Button from '../../ui/Button'
import Field from '../../ui/Field'
import Notice from '../../ui/Notice'
import KeyPoints from '../recall/Feedback'

const MARKS = { got: 'Got it', partly: 'Partly', missed: 'Missed' }

// The API groups by UTC month; a page can end, and the next begin, in the middle of one.
function byMonth(pages) {
  const months = new Map()
  const seen = new Set()
  for (const entry of pages.flatMap((p) => p.months.flatMap((m) => m.entries))) {
    if (seen.has(entry.id)) continue
    seen.add(entry.id)
    const month = monthLabel(entry.created_at)
    months.set(month, [...(months.get(month) ?? []), entry])
  }
  return [...months]
}

function Feedback({ entry }) {
  const [open, setOpen] = useState(false)
  return (
    <details className="mt-1" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary className="min-h-11 py-2.5 text-sm font-bold">{open ? 'Hide feedback' : 'Show feedback'}</summary>
      <KeyPoints points={entry.key_points} feedback={entry.feedback} />
    </details>
  )
}

function Entry({ entry }) {
  return (
    <article className="border-b border-line px-4 py-4 last:border-b-0 wide:px-5">
      <p className="font-mono text-[0.8125rem] text-muted">{dateLabel(entry.created_at)}</p>
      <h3 className="text-base font-bold">{shownTitle(entry.step_title, entry.step_position)}</h3>
      <p className="text-sm">
        <Link to={`/p/${entry.pathway_id}/step/${entry.step_position}`} className="inline-block py-1">
          {entry.pathway_title}
        </Link>
      </p>
      <p className="mt-2 max-w-[70ch] whitespace-pre-wrap">{entry.text}</p>
      {entry.built && (
        <>
          <p className="mt-2 font-bold">What I built</p>
          <p className="max-w-[70ch] whitespace-pre-wrap">{entry.built}</p>
        </>
      )}
      <p className="mt-2 text-sm text-muted">Self-check: {MARKS[entry.mark]}</p>
      {entry.feedback && <Feedback entry={entry} />}
    </article>
  )
}

function Month({ name, entries }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="mt-6">
      <h2 id={id} className="mb-2 text-lg font-bold">
        {name}
      </h2>
      <div className="border border-line bg-surface">
        {entries.map((entry) => (
          <Entry key={entry.id} entry={entry} />
        ))}
      </div>
    </section>
  )
}

function Entries({ pathway }) {
  const query = useInfiniteQuery({
    queryKey: ['journal', pathway],
    queryFn: ({ pageParam, signal }) => {
      const params = new URLSearchParams({ limit: '50' })
      if (pathway) params.set('pathway', pathway)
      if (pageParam) params.set('before', pageParam)
      return api(`/api/progress/journal?${params}`, { signal })
    },
    initialPageParam: null,
    getNextPageParam: (last) => last.next_before ?? undefined,
    staleTime: 0,
  })

  const failed = query.error && (
    <Notice tone="error" className="mt-4 flex flex-wrap items-center justify-between gap-3">
      <p>{query.error.message}</p>
      <Button variant="outline" onClick={() => (query.data ? query.fetchNextPage() : query.refetch())}>
        Try again
      </Button>
    </Notice>
  )
  if (!query.data) {
    return (
      failed || (
        <p role="status" className="mt-4 text-muted">
          Opening your journal…
        </p>
      )
    )
  }
  const months = byMonth(query.data.pages)
  if (!months.length) return <p className="mt-4">Your journal fills up as you recall steps.</p>
  return (
    <>
      {months.map(([name, entries]) => (
        <Month key={name} name={name} entries={entries} />
      ))}
      {failed}
      {query.hasNextPage && (
        <Button variant="outline" className="mt-4" onClick={() => query.fetchNextPage()} disabled={query.isFetchingNextPage}>
          {query.isFetchingNextPage ? 'Loading…' : 'Show older'}
        </Button>
      )}
    </>
  )
}

function Filter({ pathway, onChange }) {
  const { data = [] } = useQuery({
    queryKey: ['pathways'],
    queryFn: ({ signal }) => api('/api/pathways/', { signal }),
  })
  // Until the list arrives, or for a deleted one, the chosen id still needs an option.
  const unknown = pathway && !data.some((p) => p.id === pathway)
  return (
    <Field label="Pathway" as="select" value={pathway} onChange={(event) => onChange(event.target.value)} className="mt-4 max-w-md">
      <option value="">All pathways</option>
      {unknown && <option value={pathway}>This pathway</option>}
      {data.map((p) => (
        <option key={p.id} value={p.id}>
          {p.title}
        </option>
      ))}
    </Field>
  )
}

export default function JournalPage() {
  const signedIn = useAuthStore((s) => Boolean(s.token))
  const [params, setParams] = useSearchParams()
  const pathway = params.get('pathway') ?? ''
  useTitle('Journal')
  if (!signedIn) return <Navigate to="/signin?next=%2Fjournal" replace />

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-3xl font-bold">Journal</h1>
      <Filter pathway={pathway} onChange={(value) => setParams(value ? { pathway: value } : {})} />
      <Entries pathway={pathway} />
    </div>
  )
}
