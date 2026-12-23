// Shown on a hosted copy while its sleeping server starts. It stays at the foot of the screen, over
// nothing: the pages above it stay readable, and whatever was asked for arrives when the server does.
import { useEffect } from 'react'
import { apiBase, tryAgain, useWake, whenAwake } from '../lib/wake'
import Button from './Button'

export default function WakeNotice() {
  const status = useWake((s) => s.status)
  const hosted = Boolean(apiBase())

  useEffect(() => {
    if (hosted) whenAwake() // opening the site starts the server
  }, [hosted])

  if (!hosted) return null
  return (
    // Above the guide, which covers a phone's whole screen. Always there, so what appears in it is read out.
    <div role="status" className="sticky bottom-0 z-40 mt-auto print:hidden">
      {status !== 'quiet' && (
        <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 border-t border-field bg-surface px-4 py-3 text-sm">
          <p>Waking up Itera. This takes about a minute.</p>
          {status === 'late' && (
            <Button variant="outline" onClick={tryAgain}>
              Try again
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
