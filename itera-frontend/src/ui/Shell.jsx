import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useGuideTarget } from '../hooks/useGuideTarget'
import { useMediaQuery, WIDE } from '../lib/media'
import TopBar from './TopBar'
import WakeNotice from './WakeNotice'

const GuidePanel = lazy(() => import('../features/guide/GuidePanel'))

export default function Shell({ children }) {
  const target = useGuideTarget()
  const wide = useMediaQuery(WIDE)
  const [openFor, setOpenFor] = useState(null) // the pathway the panel is open on
  const [keptFor, setKeptFor] = useState(null) // and the one it has been opened on: closed, it stays loaded
  const opener = useRef(null)
  const wasOpen = useRef(false)
  if (openFor && openFor !== target?.pid) setOpenFor(null)
  const open = Boolean(target) && openFor === target.pid
  const covered = open && !wide // full screen on a phone

  useEffect(() => {
    if (wasOpen.current && !open) opener.current?.focus()
    wasOpen.current = open
  }, [open])

  const skip = (event) => {
    event.preventDefault()
    document.getElementById('main').focus()
  }
  const guide = target && {
    open,
    onOpen: () => {
      setKeptFor(target.pid)
      setOpenFor(target.pid)
    },
  }
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        onClick={skip}
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-20 focus:bg-surface focus:px-4 focus:py-3"
      >
        Skip to content
      </a>
      <TopBar guide={guide} guideRef={opener} inert={covered} />
      <main
        id="main"
        tabIndex={-1}
        inert={covered}
        className="mx-auto w-full max-w-7xl flex-1 px-4 py-7 focus:outline-none wide:px-8"
      >
        {children}
      </main>
      <WakeNotice />
      {target && keptFor === target.pid && (
        <Suspense fallback={null}>
          <GuidePanel key={target.pid} pid={target.pid} step={target.step} open={open} onClose={() => setOpenFor(null)} />
        </Suspense>
      )}
    </div>
  )
}
