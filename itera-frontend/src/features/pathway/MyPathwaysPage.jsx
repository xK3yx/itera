// Every pathway the learner has: from their account, or, signed out, from this device.
import { useTitle } from '../../hooks/useTitle'
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { pathwayQuery } from '../../hooks/usePathway'
import { api } from '../../lib/api'
import { endOfToday, onDay } from '../../lib/dates'
import { devicePathways, forgetPathway } from '../../lib/devicePathways'
import useAuthStore from '../../store/authStore'
import Button from '../../ui/Button'
import Notice from '../../ui/Notice'

const STATUS = { building: 'Still building', failed: "Couldn't be built" }

function Row({ pathway, children }) {
  const { id, title, status, created_at, recalled, learned, step_count, due } = pathway
  return (
    <li className="border-b border-line px-4 py-3 last:border-b-0 wide:px-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6">
        <h2 className="min-w-0 text-lg font-bold">
          <Link to={`/p/${id}`} className="inline-block py-1.5">
            {title}
          </Link>
        </h2>
        {created_at && <p className="font-mono text-[0.8125rem] text-muted">Made {onDay(created_at)}</p>}
      </div>
      {STATUS[status] ? (
        <p className="text-sm text-muted">{STATUS[status]}</p>
      ) : (
        step_count !== undefined && (
          <p className="flex flex-wrap gap-x-4 text-sm">
            <span>
              {recalled} of {step_count} recalled, {learned} learned
            </span>
            {due > 0 && <span className="font-bold text-red-ink">{due} due</span>}
          </p>
        )
      )}
      {children}
    </li>
  )
}

function Rows({ children }) {
  return (
    <ul aria-label="Your pathways" className="mt-5 border border-line bg-surface">
      {children}
    </ul>
  )
}

function Empty() {
  return (
    <p className="mt-4">
      <span>No pathways yet.</span> <Link to="/">Start one</Link>
    </p>
  )
}

// Deleting takes the journal with it, so it asks first.
function Delete({ pathway, onDeleted }) {
  const queryClient = useQueryClient()
  const [asking, setAsking] = useState(false)
  const opener = useRef(null)
  const keep = useRef(null)
  const asked = useRef(false)
  const remove = useMutation({
    mutationFn: () => api(`/api/pathways/${encodeURIComponent(pathway.id)}`, { method: 'DELETE' }),
    onSuccess: () => {
      onDeleted()
      queryClient.setQueryData(['pathways'], (list) => list?.filter((p) => p.id !== pathway.id))
      queryClient.removeQueries({ queryKey: ['pathway', pathway.id] })
      queryClient.invalidateQueries({ queryKey: ['review'] })
    },
  })

  useEffect(() => {
    if (asking) keep.current.focus()
    else if (asked.current) opener.current.focus()
    asked.current = asking
  }, [asking])

  if (!asking) {
    return (
      <button
        ref={opener}
        type="button"
        onClick={() => setAsking(true)}
        aria-label={`Delete ${pathway.title}`}
        className="min-h-11 text-sm text-muted underline underline-offset-2 hover:text-ink"
      >
        Delete
      </button>
    )
  }
  return (
    <div className="mt-2 border border-field p-3">
      <p className="text-sm">Delete this pathway? Its journal entries are deleted too.</p>
      {remove.error && (
        <Notice tone="error" className="mt-2">
          {remove.error.message}
        </Notice>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button onClick={() => remove.mutate()} disabled={remove.isPending}>
          Delete pathway
        </Button>
        <button
          ref={keep}
          type="button"
          onClick={() => {
            remove.reset()
            setAsking(false)
          }}
          className="min-h-11 border border-field bg-surface px-4.5 text-sm font-bold hover:bg-tab"
        >
          Keep it
        </button>
      </div>
    </div>
  )
}

function AccountList({ onDeleted }) {
  const { data, error, refetch } = useQuery({
    queryKey: ['pathways'],
    queryFn: ({ signal }) => api(`/api/pathways/?by=${encodeURIComponent(endOfToday())}`, { signal }),
    staleTime: 0, // recalls and builds since the last visit
  })
  if (!data && error) {
    return (
      <Notice tone="error" className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p>{error.message}</p>
        <Button variant="outline" onClick={() => refetch()}>
          Try again
        </Button>
      </Notice>
    )
  }
  if (!data) {
    return (
      <p role="status" className="mt-4 text-muted">
        Opening your pathways…
      </p>
    )
  }
  if (!data.length) return <Empty />
  return (
    <Rows>
      {data.map((pathway) => (
        <Row key={pathway.id} pathway={pathway}>
          <Delete pathway={pathway} onDeleted={onDeleted} />
        </Row>
      ))}
    </Rows>
  )
}

function DeviceList() {
  const stored = devicePathways()
  // The device keeps a title only; each pathway says whether it is building or failed.
  const statuses = useQueries({ queries: stored.map((p) => pathwayQuery(p.id)) }).map((q) => q.data?.status)
  const listed = stored.map((p, n) => ({ ...p, status: statuses[n] }))
  const shown = listed.filter((p) => p.status !== 'failed')
  const gone = listed.filter((p) => p.status === 'failed').map((p) => p.id).join()

  // A failed build is nothing to keep.
  useEffect(() => {
    if (gone) gone.split(',').forEach(forgetPathway)
  }, [gone])

  if (!shown.length) return <Empty />
  return (
    <>
      <p className="mt-2 text-muted">
        Saved on this device only. <Link to="/signin?next=%2Fpathways">Sign in to keep them.</Link>
      </p>
      <Rows>
        {shown.map((pathway) => (
          <Row key={pathway.id} pathway={pathway} />
        ))}
      </Rows>
    </>
  )
}

export default function MyPathwaysPage() {
  const signedIn = useAuthStore((s) => Boolean(s.token))
  const heading = useRef(null)
  useTitle('Your pathways')
  return (
    <div className="mx-auto max-w-3xl">
      <h1 ref={heading} tabIndex={-1} className="text-3xl font-bold focus:outline-none">
        Your pathways
      </h1>
      {signedIn ? <AccountList onDeleted={() => heading.current.focus()} /> : <DeviceList />}
    </div>
  )
}
