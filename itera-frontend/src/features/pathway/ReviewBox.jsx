// The review box: four columns of cards, each coming back less often than the one before.
import { shownTitle } from '../../lib/stepTitle'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useReview, useReviewSwitch } from '../../hooks/useProgress'
import { onDay } from '../../lib/dates'
import { DESK, useMediaQuery } from '../../lib/media'
import useAuthStore from '../../store/authStore'
import Button from '../../ui/Button'
import { ChevronIcon } from '../../ui/icons'
import Notice from '../../ui/Notice'

const INTERVALS = ['1 day', '3 days', '1 week', '1 month']
const cardsWord = (n) => `${n} ${n === 1 ? 'card' : 'cards'}`

function Boxes({ boxes }) {
  const most = Math.max(1, ...boxes.map((b) => b.cards))
  return (
    <ul aria-label="Boxes" className="grid grid-cols-4 items-end gap-2">
      {boxes.map((box, n) => (
        <li key={box.box} className="flex flex-col items-center gap-1.5 text-center text-xs">
          <div
            aria-hidden="true"
            style={{ height: 8 + Math.round((62 * box.cards) / most) }}
            className={`w-full border ${box.due ? 'border-red bg-due' : 'border-line bg-box'}`}
          />
          <p className="font-mono">
            {cardsWord(box.cards)}{box.due > 0 && ","}
            {box.due > 0 && ' '}
            {box.due > 0 && <span className="block text-red-ink">{box.due} due</span>}
          </p>
          <p className="font-bold">{INTERVALS[n]}</p>
        </li>
      ))}
    </ul>
  )
}

function Due({ data }) {
  if (data.total_due === 0) {
    return (
      <p className="border-t border-line pt-3 text-sm">
        {data.next_due_at ? `Nothing due. Next card ${onDay(data.next_due_at)}.` : 'Nothing due. A card you recall comes back here.'}
      </p>
    )
  }
  return (
    <>
      <div className="border-t border-line pt-3 text-sm">
        <h3 id="due-title" className="mb-1.5 font-bold">
          Due today
        </h3>
        <ul aria-labelledby="due-title" className="flex flex-col gap-1.5">
          {data.due.map((card) => (
            <li key={card.step_id}>
              {shownTitle(card.step_title, card.step_position)} · {card.pathway_title}
            </li>
          ))}
        </ul>
        {data.total_due > data.due.length && <p className="text-muted">and {data.total_due - data.due.length} more</p>}
      </div>
      <Button to="/review">Start review ({cardsWord(data.total_due)})</Button>
    </>
  )
}

function Contents({ pathway, review }) {
  const change = useReviewSwitch(pathway.id)

  return (
    <>
      <p className="text-[0.8125rem] text-muted">Cards move right each time you recall them, and come back less often.</p>
      {review.data ? (
        <>
          <Boxes boxes={review.data.boxes} />
          <Due data={review.data} />
        </>
      ) : review.error ? (
        <Notice tone="error">
          <p>{review.error.message}</p>
          <Button variant="outline" className="mt-2" onClick={() => review.refetch()}>
            Try again
          </Button>
        </Notice>
      ) : (
        <p role="status" className="text-muted">
          Opening your box…
        </p>
      )}
      {pathway.owned_by_me && (
        <label className="flex min-h-11 cursor-pointer items-center justify-between gap-3 border-t border-line pt-2 text-sm">
          Spaced review for this pathway
          <input
            type="checkbox"
            role="switch"
            checked={pathway.review_enabled}
            disabled={change.isPending}
            onChange={(event) => change.mutate(event.target.checked)}
            className="size-5 shrink-0 accent-action"
          />
        </label>
      )}
      {change.error && <Notice tone="error">{change.error.message}</Notice>}
    </>
  )
}

export default function ReviewBox({ pathway, next }) {
  const desk = useMediaQuery(DESK)
  const [open, setOpen] = useState(false)
  const signedIn = useAuthStore((s) => Boolean(s.token))
  const review = useReview()
  const due = signedIn ? review.data?.total_due : 0

  const body = signedIn ? (
    <Contents pathway={pathway} review={review} />
  ) : (
    <>
      <p className="text-sm text-muted">
        Cards you recall come back after a day, 3 days, a week and a month, so what you learn stays with you.
      </p>
      <p className="text-sm">
        <Link to={`/signin?next=${encodeURIComponent(next)}`}>Sign in</Link> to use the review box.
      </p>
    </>
  )

  if (desk) {
    return (
      <section aria-labelledby="review-title" className="flex flex-col gap-3.5 border border-line bg-surface p-5.5">
        <h2 id="review-title" className="text-base font-bold">
          Review box
        </h2>
        {body}
      </section>
    )
  }
  return (
    <section aria-label="Review box" className="border border-line bg-surface">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-h-12 w-full items-center justify-between gap-3 px-4 text-left font-bold">
        {due ? (
          <span>
            Review box: <span className="font-mono text-red-ink">{due} due</span>
          </span>
        ) : (
          'Review box'
        )}
        <ChevronIcon open={open} />
      </button>
      {open && <div className="flex flex-col gap-3.5 px-4 pb-4">{body}</div>}
    </section>
  )
}
