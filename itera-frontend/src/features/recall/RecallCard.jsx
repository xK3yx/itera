// One card to recall: write on the front, turn it over, and say how it went. Used by the recall page and
// the review session. What is typed is kept on this device until it is saved.
import { shownTitle } from '../../lib/stepTitle'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api } from '../../lib/api'
import { onDay } from '../../lib/dates'
import { read, remove, write } from '../../lib/storage'
import Button from '../../ui/Button'
import Notice from '../../ui/Notice'
import KeyPoints from './Feedback'

const TEXT_MAX = 4000
const COUNT_FROM = 3500
const BUILT_MAX = 1000
// Grammarly's documented switches: its floating icons would cover the back of the card.
const NO_GRAMMARLY = { 'data-gramm': 'false', 'data-gramm_editor': 'false', 'data-enable-grammarly': 'false' }
const FEEDBACK_WAIT_MS = 90_000 // a model that thinks can take longer than other requests may
const MARKS = [
  ['got', 'Got it', 'You explained it without looking.'],
  ['partly', 'Partly', 'Some of it, with gaps.'],
  ['missed', 'Missed', "You couldn't recall it."],
]
const BOXES = { 1: '1-day', 2: '3-day', 3: '1-week', 4: '1-month' }

// Where the card went. No card means spaced review is off for this pathway.
function movement(mark, card) {
  if (!card) return null
  if (card.learned_at) return 'Learned. It leaves the review box and stays in your journal.'
  // A card marked for the first time hasn't been in a box to stay in or go back to.
  const went = mark === 'got' ? 'Moves to' : card.first ? 'Goes in' : mark === 'partly' ? 'Stays in' : 'Back to'
  return `${went} the ${BOXES[card.box]} box. Back ${onDay(card.due_at)}.`
}

// The step's own exercise, to jog the memory of what was built.
function exercise(sets = []) {
  if (sets[0]?.task) return sets[0].name
  return sets.length ? `Problem sets: ${sets.map((s) => s.name).join(', ')}` : null
}

const FACE = 'card-stack flex min-w-0 flex-col border border-line bg-surface'
const HEADER = 'border-b-2 border-red px-4 pt-4.5 pb-3 wide:px-7'
const TITLE = 'text-[1.5rem] font-bold focus:outline-none'
const BODY = 'ruled flex-1 px-4 pb-5 wide:px-7'
const FOOTER = 'border-t border-line px-4 py-4 wide:px-7'

export default function RecallCard({ step, pathwayId, onSaved, onSaving, onNext, nextLabel = 'Next card', focusOnOpen = false }) {
  const id = useId()
  const draftKey = `itera-draft:${step.id}`
  const [draft, setDraft] = useState(() => ({ text: '', built: '', ...read(draftKey, {}) }))
  const [side, setSide] = useState('front')
  const [turned, setTurned] = useState(false) // nothing moves, and the back stays blank, until the first flip
  const [empty, setEmpty] = useState(false)
  const [mark, setMark] = useState(null)
  const sending = useRef(false)
  const frontTitle = useRef(null)
  const backTitle = useRef(null)
  const savedNote = useRef(null)
  const queryClient = useQueryClient()
  const { pathname } = useLocation()
  const help = exercise(step.problem_sets)

  const save = useMutation({
    mutationFn: (chosen) =>
      api(`/api/progress/pathways/${encodeURIComponent(pathwayId)}/steps/${step.id}/recall`, {
        method: 'POST',
        body: { text: draft.text.trim(), built: draft.built.trim() || undefined, mark: chosen },
      }),
    onSuccess: (_, chosen) => {
      remove(draftKey)
      for (const key of [['review'], ['pathway', pathwayId], ['pathways'], ['journal']]) {
        queryClient.invalidateQueries({ queryKey: key })
      }
      onSaved?.(chosen)
    },
    onSettled: () => {
      sending.current = false
      onSaving?.(false)
    },
  })
  const saved = save.data

  const available = useQuery({
    queryKey: ['guide', 'available'],
    queryFn: ({ signal }) => api('/api/guide/available', { signal }),
    enabled: Boolean(saved),
  })
  const feedback = useMutation({
    mutationFn: () => api(`/api/progress/entries/${saved.entry.id}/feedback`, { method: 'POST', timeout: FEEDBACK_WAIT_MS }),
  })

  // Pressing Next or Skip replaces the card, so the new one takes the focus.
  useEffect(() => {
    if (focusOnOpen) frontTitle.current.focus()
  }, [focusOnOpen])
  useEffect(() => {
    if (turned) (side === 'back' ? backTitle : frontTitle).current.focus()
  }, [side, turned])
  useEffect(() => {
    if (saved) savedNote.current.focus()
  }, [saved])

  const type = (field) => (event) => {
    const next = { ...draft, [field]: event.target.value }
    setDraft(next)
    write(draftKey, next)
    setEmpty(false)
  }

  const flip = (event) => {
    event.preventDefault()
    if (!draft.text.trim()) return setEmpty(true)
    setTurned(true)
    setSide('back')
  }

  // A ref, not state: two clicks land before the screen updates.
  const choose = (chosen) => {
    if (sending.current) return
    sending.current = true
    setMark(chosen)
    onSaving?.(true)
    save.mutate(chosen)
  }

  const ended = save.error?.status === 401

  return (
    <>
      {/* Hidden, not removed, so the card doesn't jump while it turns. */}
      <p className={`mb-3 ${turned ? 'invisible' : ''}`}>Write what you remember without looking. The key points are on the back.</p>
      <div className="flip-scene">
        <div className="flip-lift" data-turn={turned ? side : undefined}>
          <div className="flip" data-side={side}>
            <article className={`flip-face flip-front ${FACE}`} inert={side === 'back'}>
              <header className={HEADER}>
                <h2 id={`${id}-question`} ref={frontTitle} tabIndex={-1} className={TITLE}>
                  Explain <em>{shownTitle(step.title, step.position)}</em> in your own words.
                </h2>
              </header>
              <form onSubmit={flip} className="flex flex-1 flex-col">
                <textarea
                  {...NO_GRAMMARLY}
                  aria-labelledby={`${id}-question`}
                  aria-describedby={empty ? `${id}-empty` : undefined}
                  aria-invalid={empty || undefined}
                  className="lined-field min-h-[176px] px-4 wide:px-7"
                  placeholder="Write here"
                  rows={5}
                  maxLength={TEXT_MAX}
                  value={draft.text}
                  onChange={type('text')}
                />
                {/* A plain strip between the two writing areas. */}
                <div className="px-4 pt-4 pb-2 wide:px-7">
                  {draft.text.length >= COUNT_FROM && (
                    <p className="mb-2 font-mono text-[0.8125rem] text-muted">
                      {draft.text.length} of {TEXT_MAX} characters
                    </p>
                  )}
                  {empty && (
                    <p id={`${id}-empty`} role="alert" className="mb-2 font-bold text-red-ink">
                      Write a few words first, then flip the card.
                    </p>
                  )}
                  <label htmlFor={`${id}-built`} className="block font-bold">
                    What did you build or solve? <span className="font-normal text-muted">(optional)</span>
                  </label>
                  {help && (
                    <p id={`${id}-help`} className="text-muted">
                      {help}
                    </p>
                  )}
                </div>
                <textarea
                  {...NO_GRAMMARLY}
                  id={`${id}-built`}
                  aria-describedby={help ? `${id}-help` : undefined}
                  className="lined-field -mb-px min-h-[74px] grow px-4 wide:px-7"
                  placeholder="Write here"
                  rows={2}
                  maxLength={BUILT_MAX}
                  value={draft.built}
                  onChange={type('built')}
                />
                <div className={FOOTER}>
                  <Button type="submit" variant="recall" className="w-full wide:w-auto">
                    Flip the card
                  </Button>
                </div>
              </form>
            </article>

            {/* Always there, so it can fade in; blank until the first flip. */}
            <article className={`flip-face flip-back ${FACE}`} inert={side === 'front'}>
              {turned && (
                <>
                    <header className={HEADER}>
                      <h2 ref={backTitle} tabIndex={-1} className={TITLE}>
                        Your words and the key points
                      </h2>
                    </header>
                    <div className={`${BODY} grid content-start gap-x-8 wide:grid-cols-2`}>
                      <section aria-labelledby={`${id}-wrote`} className="min-w-0 whitespace-pre-wrap">
                        <h3 id={`${id}-wrote`} className="font-bold leading-[34px]">
                          You wrote
                        </h3>
                        <p>{draft.text.trim() || saved?.entry.text}</p>
                        {draft.built.trim() && (
                          <>
                            <h3 className="font-bold leading-[34px]">What you built</h3>
                            <p>{draft.built.trim()}</p>
                          </>
                        )}
                      </section>
                      <KeyPoints points={step.key_points} feedback={feedback.data?.feedback} />
                    </div>

                    <div className={FOOTER}>
                      {saved ? (
                        <>
                          <div ref={savedNote} tabIndex={-1} role="status" className="focus:outline-none">
                            <p className="font-bold">Saved to your journal</p>
                            <p className="text-sm">{movement(mark, saved.card)}</p>
                          </div>
                          {feedback.error && (
                            <Notice tone="error" className="mt-3">
                              {feedback.error.message}
                            </Notice>
                          )}
                          <div className="mt-3 flex flex-wrap gap-3">
                            {available.data?.available && step.key_points.length > 0 && !feedback.data && (
                              <Button variant="outline" onClick={() => feedback.mutate()} disabled={feedback.isPending}>
                                {feedback.isPending ? 'Reading your words…' : 'Get feedback'}
                              </Button>
                            )}
                            <Button onClick={onNext}>{nextLabel}</Button>
                          </div>
                        </>
                      ) : (
                        <>
                          <fieldset>
                            <legend className="mb-2 font-bold">How did it go?</legend>
                            <div className="grid gap-2 wide:grid-cols-3">
                              {MARKS.map(([value, label, hint]) => (
                                <button
                                  key={value}
                                  type="button"
                                  aria-pressed={mark === value}
                                  disabled={save.isPending || ended}
                                  onClick={() => choose(value)}
                                  className="min-h-11 border border-field bg-surface px-3 py-2 text-left transition-colors hover:bg-tab aria-pressed:border-ink aria-pressed:bg-tab disabled:opacity-60"
                                >
                                  <span className="block font-bold">{label}</span>
                                  <span className="block text-[0.8125rem] text-muted">{hint}</span>
                                </button>
                              ))}
                            </div>
                          </fieldset>
                          {ended && (
                            <Notice tone="error" className="mt-3">
                              Your sign-in ended. Sign in and your words will be here.{' '}
                              <Link to={`/signin?next=${encodeURIComponent(pathname)}`}>Sign in</Link>
                            </Notice>
                          )}
                          {save.error && !ended && (
                            <Notice tone="error" className="mt-3 flex flex-wrap items-center justify-between gap-3">
                              <p>{save.error.message}</p>
                              <Button variant="outline" onClick={() => choose(mark)}>
                                Try again
                              </Button>
                            </Notice>
                          )}
                          <button
                            type="button"
                            onClick={() => setSide('front')}
                            disabled={save.isPending}
                            className="mt-2 min-h-11 text-sm underline underline-offset-2"
                          >
                            Back to my words
                          </button>
                        </>
                      )}
                    </div>
                </>
              )}
            </article>
          </div>
        </div>
      </div>
    </>
  )
}
