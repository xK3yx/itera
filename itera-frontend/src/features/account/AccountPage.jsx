// The password and the recovery code. Both ask for the current password.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { useTitle } from '../../hooks/useTitle'
import { api } from '../../lib/api'
import useAuthStore from '../../store/authStore'
import Button from '../../ui/Button'
import Field from '../../ui/Field'
import Notice from '../../ui/Notice'
import Panel from '../../ui/Panel'
import RecoveryCode from '../auth/RecoveryCode'
import { PASSWORD_RULE } from '../auth/rules'

const CURRENT = { name: 'current', label: 'Current password', autoComplete: 'current-password' }
const NEW = { name: 'password', label: 'New password', autoComplete: 'new-password', hint: PASSWORD_RULE }

// A titled form of password fields. It empties itself when the action works.
function PasswordForm({ title, fields, submit, busyLabel, action, children }) {
  const id = useId()
  const [values, setValues] = useState({})
  const [result, setResult] = useState({})
  const [busy, setBusy] = useState(false)

  const onSubmit = async (event) => {
    event.preventDefault()
    setResult({})
    setBusy(true)
    try {
      const done = await action(values)
      setValues({})
      setResult({ done })
    } catch (failure) {
      setResult({ error: failure.message })
    }
    setBusy(false)
  }

  return (
    <Panel className="mt-5">
      <h2 id={id} className="text-lg font-bold">
        {title}
      </h2>
      {children}
      <form aria-labelledby={id} onSubmit={onSubmit} className="mt-4 flex flex-col gap-4">
        {result.error && <Notice tone="error">{result.error}</Notice>}
        {result.done && <Notice>{result.done}</Notice>}
        {fields.map(({ name, ...field }) => (
          <Field
            key={name}
            name={name}
            type="password"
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
  )
}

export default function AccountPage() {
  const user = useAuthStore((s) => (s.token ? s.user : null))
  const changePassword = useAuthStore((s) => s.changePassword)
  const queryClient = useQueryClient()
  const [code, setCode] = useState(null)
  useTitle(code ? 'Save your recovery code' : 'Account')
  // Asked afresh: what was kept at sign-in doesn't know of a code made since.
  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: ({ signal }) => api('/api/v1/auth/me', { signal }),
    enabled: Boolean(user),
    staleTime: 0,
  })
  if (!user) return <Navigate to="/signin?next=%2Faccount" replace />
  if (code) return <RecoveryCode code={code} email={user.email} replaced onSaved={() => setCode(null)} />

  return (
    <div className="mx-auto max-w-md">
      <h1 className="text-3xl font-bold">Account</h1>
      <p className="mt-2 break-words text-muted">
        {user.username} · {user.email}
      </p>
      <PasswordForm
        title="Change password"
        fields={[CURRENT, NEW]}
        submit="Change password"
        busyLabel="Changing…"
        action={async ({ current, password }) => {
          await changePassword(current, password)
          return 'Password changed. Any other sign-in of this account has ended.'
        }}
      />
      <PasswordForm
        title="Recovery code"
        fields={[CURRENT]}
        submit="Make a new recovery code"
        busyLabel="Making your code…"
        action={async ({ current }) => {
          const made = await api('/api/v1/auth/recovery-code', { method: 'POST', body: { current_password: current } })
          queryClient.setQueryData(['me'], (was) => was && { ...was, has_recovery_code: true })
          setCode(made.recovery_code)
        }}
      >
        <p className="mt-2">The way back in if you forget your password. A new code replaces the old one.</p>
        {me?.has_recovery_code === false && (
          <p className="mt-2 text-muted">You have no recovery code yet. Make one, in case you forget your password.</p>
        )}
      </PasswordForm>
    </div>
  )
}
