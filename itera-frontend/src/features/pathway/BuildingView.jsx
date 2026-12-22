import { useTitle } from '../../hooks/useTitle'
import { shownTitle } from '../../lib/stepTitle'
import { useLocation, useNavigate } from 'react-router-dom'
import { hoursLabel } from '../../lib/dates'
import Button from '../../ui/Button'
import Notice from '../../ui/Notice'

function Card({ step }) {
  return (
    <article className="border border-line bg-surface">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 border-b-2 border-red px-4 pt-3.5 pb-2.5 wide:px-7">
        <h2 className="min-w-0 text-xl font-bold">{shownTitle(step.title, step.position)}</h2>
        <p className="font-mono text-[0.8125rem] text-muted">
          step {step.position} · {hoursLabel(step.hours)}
        </p>
      </header>
      <p className="ruled px-4 pb-4 wide:px-7">{step.goal}</p>
    </article>
  )
}

export default function BuildingView({ pathway, lost }) {
  const navigate = useNavigate()
  const form = useLocation().state?.form
  const title = pathway.title || pathway.skill
  const count = pathway.steps.length
  useTitle(title)

  if (pathway.status === 'failed') {
    return (
      <div className="mx-auto max-w-2xl">
        <h1 className="text-3xl font-bold">{title}</h1>
        <Notice tone="error" className="mt-4">
          {pathway.error}
        </Notice>
        <Button className="mt-4" onClick={() => navigate('/', { state: { form: form ?? { text: title } } })}>
          Try again
        </Button>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-3xl font-bold">{title}</h1>
      <div className="mt-1 flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="text-muted">Writing your pathway. Each card can be read as it arrives.</p>
        <p role="status" className="font-mono text-sm">
          {count ? `${count} ${count === 1 ? 'card' : 'cards'} so far` : 'No cards yet'}
        </p>
      </div>
      {lost && (
        <Notice className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p>The connection keeps dropping. Reload to see the newest cards.</p>
          <Button variant="outline" onClick={() => window.location.reload()}>
            Reload
          </Button>
        </Notice>
      )}
      <ol className="mt-5 flex flex-col gap-4">
        {pathway.steps.map((step) => (
          <li key={step.position}>
            <Card step={step} />
          </li>
        ))}
      </ol>
    </div>
  )
}
