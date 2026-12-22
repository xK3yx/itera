// One step as an index card: a red top rule and a ruled body. Every line sits on a 34px rule.
import { shownTitle } from '../../lib/stepTitle'
import { useId } from 'react'
import { useTicks } from '../../hooks/useProgress'
import { bookTitle } from '../../lib/books'
import { hoursLabel } from '../../lib/dates'
import ExternalLink from '../../ui/ExternalLink'
import Notice from '../../ui/Notice'

// The backend writes these four kinds; anything else goes under Read.
const GROUPS = [
  ['Watch', (kind) => kind === 'lecture' || kind === 'video'],
  ['Read', (kind) => kind !== 'lecture' && kind !== 'video' && kind !== 'practice'],
  ['Extra practice', (kind) => kind === 'practice'],
]

function Group({ name, children }) {
  const id = useId()
  return (
    <>
      <h3 id={id} className="font-bold leading-[34px]">
        {name}
      </h3>
      <ul aria-labelledby={id}>{children}</ul>
    </>
  )
}

// The sample on the start page is read, not used: the same words with nothing to press.
function Out({ live, href, ...props }) {
  return live ? <ExternalLink href={href} {...props} /> : <span {...props} />
}

function Resource({ resource, live }) {
  const { title, url, source, note } = resource
  return (
    <li>
      <Out live={live} href={url}>
        {title}
      </Out>
      {source && source !== title && <span className="text-muted"> {'·\u00a0'}{source}</span>}
      {note && <span className="text-muted"> ({note})</span>}
    </li>
  )
}

// The one thing to do by hand, on a step with nothing else to practise with. No link, so the words tick the box.
function Task({ task, ticks }) {
  const { done = [], toggle } = ticks
  const ticked = done.includes(0)
  return (
    <fieldset className="min-w-0">
      <legend className="font-bold leading-[34px]">Practice</legend>
      <label className="flex cursor-pointer items-start pointer-coarse:min-h-[68px]">
        <input type="checkbox" checked={ticked} onChange={() => toggle(0)} className="mt-[7px] mr-4 size-5 shrink-0 accent-action" />
        <span className={`min-w-0 ${ticked ? 'text-muted line-through' : ''}`}>{task}</span>
      </label>
    </fieldset>
  )
}

function ProblemSets({ sets, ticks }) {
  const { done = [], toggle } = ticks ?? {}
  return (
    <fieldset className="min-w-0">
      <legend className="font-bold leading-[34px]">Problem sets</legend>
      <ul>
        {sets.map((set, number) => (
          // Under a finger a row is two rules tall, and its words stay on the first of them.
          <li key={set.url} className={`flex items-start ${ticks ? 'pointer-coarse:min-h-[68px]' : ''}`}>
            {/* The label is the box's hit area: 44px wide, and as tall as the row. */}
            {ticks && (
              <label className="flex h-[34px] w-9 shrink-0 cursor-pointer items-start pointer-coarse:h-[68px] pointer-coarse:w-11">
                <input
                  type="checkbox"
                  aria-label={set.name}
                  checked={done.includes(number)}
                  onChange={() => toggle(number)}
                  className="mt-[7px] size-5 accent-action"
                />
              </label>
            )}
            <span className={`min-w-0 ${done.includes(number) ? 'line-through' : ''}`}>
              <Out
                live={Boolean(ticks)}
                href={set.url}
                className={`${ticks ? 'pointer-coarse:block pointer-coarse:min-h-[68px]' : ''} ${done.includes(number) ? 'text-muted' : ''}`}
              >
                {set.name}
              </Out>
            </span>
          </li>
        ))}
      </ul>
    </fieldset>
  )
}

// Without ticks the card is a picture of one: no links and no boxes.
export function CardFace({ step, ticks, children }) {
  const live = Boolean(ticks)
  const groups = GROUPS.map(([name, takes]) => [name, step.resources.filter((r) => takes(r.kind))]).filter(([, list]) => list.length)
  const unchecked = step.resources.length === 0
  const second = step.problem_sets.length > 0 || step.book

  return (
    <article className="card-stack border border-line bg-surface">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 border-b-2 border-red px-4 pt-4.5 pb-3 wide:px-7">
        <h2 className="min-w-0 text-[1.75rem] font-bold">{shownTitle(step.title, step.position)}</h2>
        <p className="font-mono text-[0.8125rem] text-muted">
          step {step.position} · {hoursLabel(step.hours)}
        </p>
      </header>
      <div className="ruled px-4 pb-5 wide:min-h-60 wide:px-7">
        <p>{step.goal}</p>
        <div className={second ? 'grid gap-x-8 wide:grid-cols-2' : ''}>
          <div className="min-w-0">
            {unchecked ? (
              <>
                <p className="text-muted">We couldn't find a checked resource for this step.</p>
                <Group name="Key points">
                  {step.key_points.map((point) => (
                    <li key={point}>{point}</li>
                  ))}
                </Group>
              </>
            ) : (
              groups.map(([name, list]) => (
                <Group key={name} name={name}>
                  {list.map((resource) => (
                    <Resource key={resource.url} resource={resource} live={live} />
                  ))}
                </Group>
              ))
            )}
          </div>
          {second && (
            <div className="min-w-0">
              {step.problem_sets[0]?.task ? (
                <Task task={step.problem_sets[0].name} ticks={ticks} />
              ) : (
                step.problem_sets.length > 0 && <ProblemSets sets={step.problem_sets} ticks={ticks} />
              )}
              {step.book && (
                <>
                  <h3 className="font-bold leading-[34px]">Read alongside</h3>
                  <p>
                    <Out live={live} href={step.book.url}>
                      {bookTitle(step.book.title)}
                    </Out>
                    {step.book.chapter_note && `, ${step.book.chapter_note}`}
                  </p>
                </>
              )}
            </div>
          )}
        </div>
      </div>
      {children}
    </article>
  )
}

export default function StepCard({ pathway, step }) {
  const { done, toggle, error } = useTicks(pathway, step)
  return (
    <CardFace step={step} ticks={{ done, toggle }}>
      {error && (
        <Notice tone="error" className="m-4">
          Your tick wasn't saved. {error.message}
        </Notice>
      )}
    </CardFace>
  )
}
