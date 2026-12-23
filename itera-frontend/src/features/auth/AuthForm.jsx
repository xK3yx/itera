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

// The two sign-in pages are one form with different fields.
export default function AuthForm({ title, fields, action, submit, busyLabel, other, forRecall, note }) {
  useTitle(title)
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [values, setValues] = useState({})
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const id = useId()

  const onSubmit = async (event) => {
    event.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await action(values)
    } catch (failure) {
      setError(failure.message)
      setBusy(false)
      return
    }
    await claimLocal()
    queryClient.resetQueries() // what was fetched signed out no longer holds
    navigate(next, { replace: true })
  }

  return (
    <div className="mx-auto max-w-md">
      <h1 id={`${id}-title`} className="text-3xl font-bold">
        {title}
      </h1>
      {isRecall(next) && (
        <p className="mt-2 text-muted">{forRecall} to save what you recall. Your pathway comes with you.</p>
      )}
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
            {busy ? busyLabel : submit}
          </Button>
        </form>
      </Panel>
      {note && <p className="mt-3 text-[0.8125rem] text-muted">{note}</p>}
      <p className="mt-4">
        {other.question}{' '}
        <Link to={`${other.to}?next=${encodeURIComponent(next)}`}>{other.label}</Link>
      </p>
    </div>
  )
}
