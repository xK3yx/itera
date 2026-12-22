// Recall one step of one pathway.
import { useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import { usePathway } from '../../hooks/usePathway'
import { useTitle } from '../../hooks/useTitle'
import { shownTitle } from '../../lib/stepTitle'
import useAuthStore from '../../store/authStore'
import Notice from '../../ui/Notice'
import RecallCard from './RecallCard'

export default function RecallPage() {
  const { pid, n } = useParams()
  const navigate = useNavigate()
  const signedIn = useAuthStore((s) => Boolean(s.token))
  const { data, error } = usePathway(pid)
  // Kept: if the sign-in ends while the learner is writing, the card stays and says so.
  const [mine, setMine] = useState(null)
  if (data?.owned_by_me && data.status === 'ready' && data !== mine) setMine(data)

  const pathway = mine?.id === pid ? mine : null
  const here = `/p/${pid}/step/${n}`
  const open = pathway?.steps.find((s) => String(s.position) === n)
  useTitle(open ? `Recall: ${shownTitle(open.title, open.position)}` : 'Recall', pathway?.title)

  if (!pathway) {
    if (!signedIn) return <Navigate to={`/signin?next=${encodeURIComponent(`${here}/recall`)}`} replace />
    if (error) return <Notice tone="error">{error.message}</Notice>
    if (!data) {
      return (
        <p role="status" className="text-muted">
          Opening your card…
        </p>
      )
    }
    if (data.status !== 'ready') return <Navigate to={`/p/${pid}`} replace />
    return (
      <p>
        Track this pathway to recall its cards. <Link to={here}>Back to the card</Link>
      </p>
    )
  }

  const at = pathway.steps.findIndex((s) => String(s.position) === n)
  if (at === -1) return <Navigate to={`/p/${pid}`} replace />
  const step = pathway.steps[at]
  const next = pathway.steps[at + 1]

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-[1.875rem] font-bold">Recall</h1>
      <p className="mt-1 mb-4 text-sm text-muted">
        Step {step.position} of {pathway.title}. <Link to={here}>Back to the card</Link>
      </p>
      <RecallCard
        key={step.id}
        step={step}
        pathwayId={pid}
        nextLabel={next ? 'Next card' : 'Back to the pathway'}
        onNext={() => navigate(next ? `/p/${pid}/step/${next.position}` : here)}
      />
    </div>
  )
}
