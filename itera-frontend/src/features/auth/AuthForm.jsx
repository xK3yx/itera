import { useTitle } from '../../hooks/useTitle'
import { useId, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import Button from '../../ui/Button'
import Field from '../../ui/Field'
import Notice from '../../ui/Notice'
import Panel from '../../ui/Panel'
import { claimLocal } from './claim'
import { isRecall, safeNext } from './next'
import RecoveryCode from './RecoveryCode'

const STILL_WORKING_AFTER_MS = 5_000

// The sign-in pages are one form with different fields. An action that answers with a recovery code
// has it shown, and saved, before going on.
export default function AuthForm({ title, intro, fields, action, submit, busyLabel, other, help, forRecall, note, replaced }) {
  const [saving, setSaving] = useState(null) // { code, claimed }
  useTitle(saving ? 'Save your recovery code' : title)
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [values, setValues] = useState({})
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [slow, setSlow] = useState(false)
  const id = useId()

  const goOn = async (claimed) => {
    await claimed
    queryClient.resetQueries() // what was fetched signed out no longer holds
    navigate(next, { replace: true })
  }

  const onSubmit = async (event) => {
    event.preventDefault()
    setError(null)
    setBusy(true)
    setSlow(false)
    const waited = setTimeout(() => setSlow(true), STILL_WORKING_AFTER_MS)
    let code
    try {
      code = await action(values)
    } catch (failure) {
      setError(failure.message)
      setBusy(false)
      return
    } finally {
      clearTimeout(waited)
    }
    const claimed = claimLocal() // at once, so leaving from the code screen loses nothing
    if (!code) return goOn(claimed)
    setBusy(false)
    setSaving({ code, claimed })
  }

  if (saving) {
    return (
      <RecoveryCode
        code={saving.code}
        email={values.email}
        replaced={replaced}
        busy={busy}
        onSaved={() => {
          setBusy(true)
          goOn(saving.claimed)
        }}
      />
    )
  }

  return (
    <div className="mx-auto max-w-md">
      <h1 id={`${id}-title`} className="text-3xl font-bold">
        {title}
      </h1>
      {isRecall(next) && (
        <p className="mt-2 text-muted">{forRecall} to save what you recall. Your pathway comes with you.</p>
      )}
      {intro && <p className="mt-2">{intro}</p>}
      <Panel className="mt-5">
        <form
          aria-labelledby={`${id}-title`}
          aria-describedby={error ? `${id}-error` : undefined}
          onSubmit={onSubmit}
          className="flex flex-col gap-4"
        >
          {error && (
            <Notice tone="error" id={`${id}-error`}>
              {error}
            </Notice>
          )}
          {fields.map(({ name, ...field }) => (
            <Field
              key={name}
              name={name}
              required
              value={values[name] ?? ''}
              onChange={(event) => setValues({ ...values, [name]: event.target.value })}
              {...field}
            />
          ))}
          <Button type="submit" disabled={busy}>
            {busy ? (slow ? 'Still working…' : busyLabel) : submit}
          </Button>
        </form>
      </Panel>
      {help && (
        <p className="mt-4">
          <Link to={`${help.to}?next=${encodeURIComponent(next)}`}>{help.label}</Link>
        </p>
      )}
      {note && <p className="mt-3 text-[0.8125rem] text-muted">{note}</p>}
      <p className="mt-4">
        {other.question}{' '}
        <Link to={`${other.to}?next=${encodeURIComponent(next)}`}>{other.label}</Link>
      </p>
    </div>
  )
}
