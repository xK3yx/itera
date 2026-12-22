// Every due card, one at a time, from all pathways. The queue is fixed when the session starts.
import { useTitle } from '../../hooks/useTitle'
import { shownTitle } from '../../lib/stepTitle'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { api } from '../../lib/api'
import { endOfToday, onDay } from '../../lib/dates'
import useAuthStore from '../../store/authStore'
import Button from '../../ui/Button'
import Notice from '../../ui/Notice'
import RecallCard from './RecallCard'

const AT_ONCE = 20

const useDue = (key, limit) =>
  useQuery({
    queryKey: ['review-session', ...key],
    queryFn: ({ signal }) => api(`/api/progress/review/due?limit=${limit}&by=${encodeURIComponent(endOfToday())}`, { signal }),
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
  })

const cards = (n) => `${n} ${n === 1 ? 'card' : 'cards'}`
const nextCard = (iso) => `Next card due ${onDay(iso)}.`

// "3 cards reviewed: 2 recalled, 1 missed." A card marked Missed was not recalled.
function summary(marks) {
  const missed = marks.filter((mark) => mark === 'missed').length
  const parts = [
    [marks.length - missed, 'recalled'],
    [missed, 'missed'],
  ]
  const said = parts.filter(([n]) => n).map(([n, word]) => `${n} ${word}`)
  return `${cards(marks.length)} reviewed: ${said.join(', ')}.`
}

function Loading({ query }) {
  if (query.error) {
    return (
      <Notice tone="error" className="flex flex-wrap items-center justify-between gap-3">
        <p>{query.error.message}</p>
        <Button variant="outline" onClick={() => query.refetch()}>
          Try again
        </Button>
      </Notice>
    )
  }
  return (
    <p role="status" className="text-muted">
      Opening your box…
    </p>
  )
}

function Finished({ round, marks, onAgain }) {
  const heading = useRef(null)
  const query = useDue([round, 'after'], 1) // what is left, and when the next card comes
  useEffect(() => heading.current.focus(), [])
  const after = query.data
  return (
    <div className="border border-line bg-surface p-5">
      <h2 ref={heading} tabIndex={-1} className="text-2xl font-bold focus:outline-none">
        Done for today
      </h2>
      <p className="mt-2">{summary(marks)}</p>
      {!after && <Loading query={query} />}
      {after?.next_due_at && <p>{nextCard(after.next_due_at)}</p>}
      {after?.total_due > 0 && (
        <Button className="mt-3" onClick={onAgain}>
          Review the next {Math.min(after.total_due, AT_ONCE)}
        </Button>
      )}
    </div>
  )
}

function Session({ due, round, onAgain }) {
  const [queue, setQueue] = useState(due)
  const [marks, setMarks] = useState([])
  const [saved, setSaved] = useState(false) // the card on screen
  const [moved, setMoved] = useState(false)
  const [saving, setSaving] = useState(false) // skipping now would count the card twice
  const card = queue[0]

  if (!card) return <Finished round={round} marks={marks} onAgain={onAgain} />

  const move = (next) => {
    setQueue(next)
    setSaved(false)
    setMoved(true)
  }

  return (
    <>
      <p className="mb-3 text-sm text-muted">
        <span className="font-mono">
          Card {Math.min(due.length, due.length - queue.length + 1)} of {due.length}
        </span>{' '}
        · {shownTitle(card.step_title, card.step_position)} · {card.pathway_title}
      </p>
      <RecallCard
        key={card.step_id}
        step={{ id: card.step_id, title: shownTitle(card.step_title, card.step_position), key_points: card.key_points, problem_sets: card.problem_sets }}
        pathwayId={card.pathway_id}
        focusOnOpen={moved}
        nextLabel={queue.length > 1 ? 'Next card' : 'Finish'}
        onSaved={(mark) => {
          setSaved(true)
          setMarks((all) => [...all, mark])
        }}
        onSaving={setSaving}
        onNext={() => move(queue.slice(1))}
      />
      {!saved && !saving && queue.length > 1 && (
        <Button variant="outline" className="mt-4" onClick={() => move([...queue.slice(1), card])}>
          Skip this card
        </Button>
      )}
    </>
  )
}

function Round({ round, onAgain }) {
  const query = useDue([round], AT_ONCE)
  // Kept: the queue must survive the sign-in ending, which empties the cache.
  const [start, setStart] = useState(null)
  if (query.data && !start) setStart(query.data)

  if (!start) return <Loading query={query} />
  if (!start.due.length) {
    return (
      <p>
        Nothing due today. {start.next_due_at ? nextCard(start.next_due_at) : 'A card you recall comes back here.'}
      </p>
    )
  }
  return <Session due={start.due} round={round} onAgain={onAgain} />
}

export default function ReviewPage() {
  const signedIn = useAuthStore((s) => Boolean(s.token))
  useTitle('Review')
  const [round, setRound] = useState(0)
  const [began, setBegan] = useState(signedIn)
  if (signedIn && !began) setBegan(true)
  if (!began) return <Navigate to="/signin?next=%2Freview" replace />

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="mb-3 text-[1.875rem] font-bold">Review</h1>
      <Round key={round} round={round} onAgain={() => setRound(round + 1)} />
    </div>
  )
}
