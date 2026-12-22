import { useTitle } from '../../hooks/useTitle'
import { useEffect } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useBuildStream } from '../../hooks/useBuildStream'
import { usePathway } from '../../hooks/usePathway'
import { forgetPathway } from '../../lib/devicePathways'
import Button from '../../ui/Button'
import Notice from '../../ui/Notice'
import BuildingView from './BuildingView'
import PathwayView from './PathwayView'

export default function PathwayPage() {
  const { pid } = useParams()
  const { data: pathway, error, refetch } = usePathway(pid)
  const following = pathway?.status === 'building' || Boolean(pathway?.books_pending)
  const lost = useBuildStream(pid, following)

  // A failed build is nothing to carry on with.
  const failed = pathway?.status === 'failed'
  useEffect(() => {
    if (failed) forgetPathway(pid)
  }, [failed, pid])

  // A pathway on screen names the tab itself.
  const missing = error?.status === 404 ? "We can't find this pathway" : error ? "We couldn't open this pathway" : null
  useTitle(pathway ? null : missing)

  if (!pathway) {
    if (error?.status === 404) {
      return (
        <div className="mx-auto max-w-2xl">
          <h1 className="text-3xl font-bold">We can't find this pathway</h1>
          <p className="mt-2">
            It may have been deleted, or the link is incomplete. <Link to="/">Start a new one</Link>
          </p>
        </div>
      )
    }
    if (error) {
      return (
        <div className="mx-auto max-w-2xl">
          <h1 className="text-3xl font-bold">We couldn't open this pathway</h1>
          <Notice tone="error" className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <p>{error.message}</p>
            <Button variant="outline" onClick={() => refetch()}>
              Try again
            </Button>
          </Notice>
        </div>
      )
    }
    return (
      <p role="status" className="text-muted">
        Opening your pathway…
      </p>
    )
  }

  if (pathway.status !== 'ready') return <BuildingView pathway={pathway} lost={lost} />

  return <PathwayView key={pid} pathway={pathway} />
}
