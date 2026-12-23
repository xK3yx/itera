// A recovery code, the one time it can be seen. It lives in the screen's memory and nowhere else.
import { useEffect, useRef, useState } from 'react'
import Button from '../../ui/Button'
import Panel from '../../ui/Panel'

function download(code, email) {
  const text = [
    'Itera recovery code',
    '',
    `Account: ${email}`,
    `Code: ${code}`,
    '',
    `If you forget your password, set a new one at ${window.location.origin}/forgot`,
    'Keep this file private: with it, anyone can take over the account.',
    '',
  ].join('\r\n')
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'itera-recovery-code.txt'
  link.click()
  URL.revokeObjectURL(url)
}

export default function RecoveryCode({ code, email, replaced, busy, onSaved }) {
  const heading = useRef(null)
  const [copied, setCopied] = useState(null)
  useEffect(() => heading.current.focus(), []) // the screen changed under the learner

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code)
      setCopied('Copied')
    } catch {
      setCopied("Couldn't copy. Select the code and copy it yourself.")
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <h1 ref={heading} tabIndex={-1} className="text-3xl font-bold focus:outline-none">
        Save your recovery code
      </h1>
      {replaced && <p className="mt-2">Your old code no longer works. This is the new one.</p>}
      <p className="mt-2">
        This code is the only way to set a new password if you forget yours. Itera shows it just this once, so keep it
        somewhere safe and private.
      </p>
      <Panel className="mt-5">
        {/* One line down to 360 px; narrower or zoomed, it breaks between groups, never inside one. */}
        <p className="border border-field bg-surface px-2 py-3 text-center font-mono text-lg font-bold select-all wide:text-xl">
          {code.split('-').map((group, i, groups) => (
            <span key={i} className="inline-block">
              {group}
              {i < groups.length - 1 && '-'}
            </span>
          ))}
        </p>
        <div className="mt-3 flex flex-wrap gap-3">
          <Button variant="outline" className="flex-1" onClick={copy}>
            Copy
          </Button>
          <Button variant="outline" className="flex-1" onClick={() => download(code, email)}>
            Download
          </Button>
        </div>
        <p role="status" className="mt-2 text-[0.8125rem] text-muted empty:mt-0">
          {copied}
        </p>
        <Button className="mt-4 w-full" disabled={busy} onClick={onSaved}>
          I've saved it
        </Button>
      </Panel>
    </div>
  )
}
