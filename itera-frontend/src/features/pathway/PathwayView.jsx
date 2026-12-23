// A ready pathway: the open step as a card, with the review box beside it.
import { useTitle } from '../../hooks/useTitle'
import { shownTitle } from '../../lib/stepTitle'
import { useMutation } from '@tanstack/react-query'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { DESK, useMediaQuery, WIDE } from '../../lib/media'
import { learnLine } from '../../lib/skill'
import useAuthStore from '../../store/authStore'
import Button from '../../ui/Button'
import ExternalLink from '../../ui/ExternalLink'
import Notice from '../../ui/Notice'
import Books from './Books'
import CourseVideo from './CourseVideo'
import FormalRoute from './FormalRoute'
import ReviewBox from './ReviewBox'
import StepCard from './StepCard'
import StepNav from './StepNav'


// The title is the course's own name, so the line above it says who teaches it instead.
function courseSource(steps) {
  const from = steps.flatMap((s) => s.resources).find((r) => r.kind === 'lecture' && r.source)?.source
  return from ? `free course from ${from}` : 'free course'
}

// The line above the title: what was asked for, and what kind of pathway answers it.
function kicker(pathway) {
  const kind = pathway.kind === 'anchored' ? courseSource(pathway.steps) : 'made for you'
  const asked = learnLine(pathway.skill)
  return asked ? `${asked} · ${kind}` : kind.charAt(0).toUpperCase() + kind.slice(1)
}

function PrintButton({ pid }) {
  return (
    <Button variant="outline" to={`/p/${pid}/print`}>
      Print
    </Button>
  )
}

function Header({ pathway, wide }) {
  const signedIn = useAuthStore((s) => Boolean(s.token))
  const navigate = useNavigate()
  const track = useMutation({
    mutationFn: () => api(`/api/pathways/${encodeURIComponent(pathway.id)}/track`, { method: 'POST' }),
    onSuccess: ({ id }) => navigate(`/p/${id}`),
  })
  const states = pathway.owned_by_me ? Object.values(pathway.progress.steps) : null
  const recalled = states?.filter((s) => s.state === 'recalled' || s.state === 'learned').length

  return (
    <header>
      <div className="flex flex-col gap-3 wide:flex-row wide:items-end wide:justify-between wide:gap-6">
        <div className="min-w-0">
          <p className="text-[0.8125rem] text-muted">
            {kicker(pathway)}
          </p>
          <h1 className="mt-1 text-[1.875rem] font-bold">{pathway.title}</h1>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-3 empty:hidden">
          {states && (
            <p className="font-mono text-sm">
              {recalled} of {pathway.steps.length} recalled
            </p>
          )}
          {signedIn && !pathway.owned_by_me && (
            <Button onClick={() => track.mutate()} disabled={track.isPending}>
              Track this pathway
            </Button>
          )}
          {wide && <PrintButton pid={pathway.id} />}
        </div>
      </div>
      {track.error && (
        <Notice tone="error" className="mt-3">
          {track.error.message}
        </Notice>
      )}
      {pathway.budget_note && <p className="mt-2 text-sm">{pathway.budget_note}</p>}
    </header>
  )
}

function BeforeYouStart({ courses }) {
  return (
    <section aria-labelledby="before-title" className="text-sm">
      <h2 id="before-title" className="inline font-bold">
        Before you start
      </h2>
      <ul className="inline">
        {courses.map((course) => (
          <li key={course.course_id} className="ml-3 inline-block">
            <ExternalLink href={course.url}>{course.title}</ExternalLink>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function PathwayView({ pathway }) {
  const { n } = useParams()
  const signedIn = useAuthStore((s) => Boolean(s.token))
  const desk = useMediaQuery(DESK)
  const wide = useMediaQuery(WIDE)
  const { steps, id: pid } = pathway
  const states = pathway.owned_by_me ? pathway.progress.steps : null

  const at = steps.findIndex((s) => String(s.position) === n)
  useTitle(at === -1 ? null : shownTitle(steps[at].title, steps[at].position), pathway.title)
  if (at === -1) {
    const current = (!n && states && steps.find((s) => states[s.id]?.state === 'current')) || steps[0]
    return <Navigate to={`/p/${pid}/step/${current.position}`} replace />
  }
  const step = steps[at]
  const next = steps[at + 1]
  const here = `/p/${pid}/step/${step.position}`
  const recall = `${here}/recall`
  const box = <ReviewBox pathway={pathway} next={here} />

  return (
    <div className="grid items-start gap-7 desk:grid-cols-[minmax(0,1fr)_22.5rem]">
      <div className="flex min-w-0 flex-col gap-3.5">
        <Header pathway={pathway} wide={wide} />
        {!desk && box}
        {pathway.before_you_start.length > 0 && <BeforeYouStart courses={pathway.before_you_start} />}
        {pathway.formal_route && (
          <FormalRoute pid={pid} route={pathway.formal_route} collapsed={pathway.formal_route_collapsed} />
        )}
        <StepNav pid={pid} steps={steps} at={at} states={states} />
        <StepCard key={step.id} pathway={pathway} step={step} />
        <div className="mt-1 flex flex-wrap gap-3">
          <Button variant="recall" to={pathway.owned_by_me ? recall : `/signin?next=${encodeURIComponent(recall)}`}>
            Recall this card
          </Button>
          {next && (
            <Button variant="outline" to={`/p/${pid}/step/${next.position}`}>
              Next card
            </Button>
          )}
        </div>
        {pathway.videos_waiting && (
          <p className="text-sm text-muted">
            Some videos are still missing. Itera adds them when YouTube&apos;s daily limit resets.
          </p>
        )}
        {!wide && (
          <div>
            <PrintButton pid={pid} />
          </div>
        )}
        {signedIn && !pathway.owned_by_me && <p className="text-sm text-muted">Track this pathway to recall its cards.</p>}
        {!next && pathway.next_course && (
          <section aria-labelledby="next-title" className="border border-line bg-surface p-4">
            <h2 id="next-title" className="font-bold">
              Where to go next
            </h2>
            <ExternalLink href={pathway.next_course.url}>{pathway.next_course.title}</ExternalLink>
          </section>
        )}
        <CourseVideo course={pathway.video_course} />
        <Books books={pathway.books} pending={pathway.books_pending} />
      </div>
      {desk && box}
    </div>
  )
}
