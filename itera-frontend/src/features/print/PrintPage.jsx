// The whole pathway as a document: black on white, addresses written out, boxes to tick with a pen.
import { useTitle } from '../../hooks/useTitle'
import { shownTitle } from '../../lib/stepTitle'
import { useId } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { useBuildStream } from '../../hooks/useBuildStream'
import { usePathway } from '../../hooks/usePathway'
import { bookTitle } from '../../lib/books'
import { hoursLabel } from '../../lib/dates'
import { learnLine } from '../../lib/skill'
import Button from '../../ui/Button'
import Notice from '../../ui/Notice'

const KINDS = [
  ['Watch', (kind) => kind === 'lecture' || kind === 'video'],
  ['Read', (kind) => kind !== 'lecture' && kind !== 'video' && kind !== 'practice'],
  ['Extra practice', (kind) => kind === 'practice'],
]

const Address = ({ url }) => (
  <a href={url} className="block text-[0.8125rem] break-all">
    {url}
  </a>
)

const Box = () => <span data-box aria-hidden="true" className="mt-1 size-3.5 shrink-0 border border-ink" />

function Part({ name, children, boxed }) {
  const id = useId()
  return (
    <div className="mt-2">
      <h3 id={id} className="font-bold">
        {name}
      </h3>
      <ul aria-labelledby={id} className={boxed ? 'grid gap-1' : 'grid list-disc gap-1 pl-5'}>
        {children}
      </ul>
    </div>
  )
}

function Section({ title, children }) {
  return (
    <section className="mt-6 break-inside-avoid">
      <h2 className="text-lg font-bold">{title}</h2>
      {children}
    </section>
  )
}

function Step({ step }) {
  const task = step.problem_sets[0]?.task
  return (
    <section className="mt-5 break-inside-avoid border-t border-line pt-3">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="text-lg font-bold">
          {step.position}. {shownTitle(step.title, step.position)}
        </h2>
        <p className="shrink-0 font-mono text-[0.8125rem]">{hoursLabel(step.hours)}</p>
      </div>
      <p>{step.goal}</p>
      {step.key_points.length > 0 && (
        <Part name="Key points">
          {step.key_points.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </Part>
      )}
      {KINDS.map(([name, takes]) => {
        const list = step.resources.filter((r) => takes(r.kind))
        return (
          list.length > 0 && (
            <Part key={name} name={name}>
              {list.map(({ url, title, source, note }) => (
                <li key={url}>
                  {title}
                  {source && source !== title && ` · ${source}`}
                  {note && ` (${note})`}
                  <Address url={url} />
                </li>
              ))}
            </Part>
          )
        )
      })}
      {step.problem_sets.length > 0 && (
        <Part name={task ? 'Practice' : 'Problem sets'} boxed>
          {step.problem_sets.map((set) => (
            <li key={set.url ?? set.name} className="flex items-start gap-2">
              <Box />
              <span className="min-w-0">
                {set.name}
                {!task && set.url && <Address url={set.url} />}
              </span>
            </li>
          ))}
        </Part>
      )}
      {step.book && (
        <Part name="Read alongside">
          <li>
            {bookTitle(step.book.title)}
            {step.book.chapter_note && `, ${step.book.chapter_note}`}
            <Address url={step.book.url} />
          </li>
        </Part>
      )}
    </section>
  )
}

function FormalRoute({ route, collapsed }) {
  return (
    <Section title={collapsed ? 'Want this formally?' : 'Formal route'}>
      <p>{route.summary}</p>
      <ol className="mt-2 list-decimal pl-5">
        {route.ladder.map((rung) => (
          <li key={rung.step}>
            <span className="font-bold">{rung.step}</span> {rung.detail}
          </li>
        ))}
      </ol>
      {route.naming_notes?.map((note) => (
        <p key={note} className="mt-2">
          {note}
        </p>
      ))}
      {route.licence_note && <p className="mt-2">{route.licence_note}</p>}
      <ul className="mt-2 grid gap-1">
        {route.sources.map((source) => (
          <li key={source.url}>
            {source.title}
            <Address url={source.url} />
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[0.8125rem]">Routes and names differ by country.</p>
    </Section>
  )
}

export default function PrintPage() {
  const { pid } = useParams()
  const { data: pathway, error } = usePathway(pid)
  useBuildStream(pid, Boolean(pathway?.books_pending)) // books can arrive after the steps

  // Also the name a browser offers for the PDF.
  useTitle(pathway?.title ?? 'Print')

  if (pathway && pathway.status !== 'ready') return <Navigate to={`/p/${pid}`} replace />

  return (
    // `print-doc` keeps the page light whatever theme the app is in (index.css).
    <main className="print-doc mx-auto max-w-3xl px-4 py-6 print:max-w-none print:p-0">
      {!pathway && (error ? <Notice tone="error">{error.message}</Notice> : <p role="status">Opening your pathway…</p>)}
      {pathway && (
        <>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3 print:hidden">
            <Link to={`/p/${pid}`}>Back to the pathway</Link>
            <Button onClick={() => window.print()}>Print</Button>
          </div>
          <h1 className="text-[1.875rem] font-bold">{pathway.title}</h1>
          <p className="text-[0.8125rem]">{[learnLine(pathway.skill), 'Itera'].filter(Boolean).join(' · ')}</p>
          {pathway.budget_note && <p className="mt-2">{pathway.budget_note}</p>}
          {pathway.books_pending && (
            <p role="status" className="mt-2 text-muted print:hidden">
              Still looking for books. Wait a moment before printing.
            </p>
          )}
          {pathway.before_you_start.length > 0 && (
            <Section title="Before you start">
              <ul className="grid gap-1">
                {pathway.before_you_start.map((course) => (
                  <li key={course.url}>
                    {course.title}
                    <Address url={course.url} />
                  </li>
                ))}
              </ul>
            </Section>
          )}
          {pathway.formal_route && <FormalRoute route={pathway.formal_route} collapsed={pathway.formal_route_collapsed} />}
          {pathway.steps.map((step) => (
            <Step key={step.id} step={step} />
          ))}
          {pathway.next_course && (
            <Section title="Where to go next">
              <p>{pathway.next_course.title}</p>
              <Address url={pathway.next_course.url} />
            </Section>
          )}
          {pathway.video_course && (
            <Section title="Whole course on video">
              <p>
                {pathway.video_course.title} · {pathway.video_course.channel}
              </p>
              <Address url={pathway.video_course.url} />
            </Section>
          )}
          {pathway.books.length > 0 && (
            <Section title="Books">
              <ul className="grid gap-2">
                {pathway.books.map((book) => (
                  <li key={book.work_key}>
                    {bookTitle(book.title)}
                    <span className="block text-[0.8125rem]">
                      {[book.authors.join(', '), book.year && `first published ${book.year}`].filter(Boolean).join(' · ')}
                    </span>
                    <Address url={book.url} />
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </>
      )}
    </main>
  )
}
