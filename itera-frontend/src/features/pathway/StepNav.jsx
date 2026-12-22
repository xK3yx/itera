// The cards of the box as tabs: five around the open one, and every step in a list.
import { shownTitle } from '../../lib/stepTitle'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { onDay } from '../../lib/dates'
import { useMediaQuery, WIDE } from '../../lib/media'
import Button from '../../ui/Button'

const SHOWN = 5
const WORDS = { not_started: 'Not started', current: 'Current', recalled: 'Recalled' }

// A long list opens at the step on screen, not at step 1.
const reveal = (row) => row?.scrollIntoView?.({ block: 'nearest' })

const stateWords = (state) =>
  state.state === 'learned' ? `Learned ${state.learned_at ? onDay(state.learned_at) : ''}`.trim() : WORDS[state.state]

export default function StepNav({ pid, steps, at, states }) {
  const wide = useMediaQuery(WIDE)
  const [open, setOpen] = useState(false)
  const to = (step) => `/p/${pid}/step/${step.position}`
  const current = steps[at]
  const start = Math.max(0, Math.min(at - 2, steps.length - SHOWN))
  const allSteps = (
    <button
      type="button"
      aria-expanded={open}
      onClick={() => setOpen(!open)}
      className="min-h-11 shrink-0 px-2 text-[0.8125rem] font-bold text-link underline underline-offset-2"
    >
      All steps
    </button>
  )

  return (
    <nav
      aria-label="Steps"
      onKeyDown={(event) => event.key === 'Escape' && setOpen(false)}
    >
      <div className="flex items-stretch gap-1.5">
        {wide ? (
          <>
            <ul aria-label="Nearby steps" className="flex min-w-0 flex-1 gap-1.5 text-[0.8125rem] font-bold">
              {steps.slice(start, start + SHOWN).map((step) => (
                <li key={step.id} className="flex min-w-0 flex-1 basis-0">
                  <Link
                    to={to(step)}
                    title={shownTitle(step.title, step.position)}
                    aria-current={step === current ? 'step' : undefined}
                    onClick={() => setOpen(false)}
                    className={`flex min-h-11 w-full min-w-0 items-center border px-3 py-1 leading-tight text-ink no-underline hover:text-ink ${
                      step === current
                        ? 'border-field border-b-[3px] border-b-red bg-surface'
                        : step.position < current.position
                          ? 'border-line bg-surface hover:border-field'
                          : 'border-line bg-tab text-muted hover:border-field'
                    }`}
                  >
                    <span className="line-clamp-2 break-words">
                      {step.position} {shownTitle(step.title, step.position)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            {allSteps}
          </>
        ) : (
          // One row: the count sits over "All steps", between the two buttons.
          <div className="flex w-full items-center justify-between gap-2">
            {at > 0 && (
              <Button variant="outline" to={to(steps[at - 1])}>
                Previous
              </Button>
            )}
            <div className="flex flex-1 flex-col items-center">
              <p className="font-mono text-[0.8125rem] leading-4">
                Step {at + 1} of {steps.length}
              </p>
              {allSteps}
            </div>
            {at < steps.length - 1 && (
              <Button variant="outline" to={to(steps[at + 1])}>
                Next
              </Button>
            )}
          </div>
        )}
      </div>
      {open && (
        <ol aria-label="All steps" className="mt-2 max-h-96 overflow-y-auto border border-line bg-surface">
          {steps.map((step) => (
            <li key={step.id} ref={step === current ? reveal : null} className="border-b border-line last:border-b-0">
              <Link
                to={to(step)}
                aria-current={step === current ? 'step' : undefined}
                onClick={() => setOpen(false)}
                className="flex min-h-11 items-center gap-3 px-3 py-2 text-ink no-underline hover:bg-tab hover:text-ink aria-[current]:font-bold"
              >
                <span className="w-6 shrink-0 font-mono text-[0.8125rem] text-muted">{step.position}</span>
                <span className="min-w-0 flex-1">{shownTitle(step.title, step.position)}</span>
                {states && <span className="shrink-0 text-right text-[0.8125rem] text-muted">{stateWords(states[step.id])}</span>}
              </Link>
            </li>
          ))}
        </ol>
      )}
    </nav>
  )
}
