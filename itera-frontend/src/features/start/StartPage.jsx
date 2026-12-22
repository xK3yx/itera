import { useQuery } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { usePathway } from '../../hooks/usePathway'
import { api } from '../../lib/api'
import { devicePathways, forgetPathway, rememberPathway } from '../../lib/devicePathways'
import useAuthStore from '../../store/authStore'
import Button from '../../ui/Button'
import Field from '../../ui/Field'
import Notice from '../../ui/Notice'

const EXAMPLES = ['Python', 'Music theory for guitar', 'Bookkeeping', 'Watercolour painting']
const EMPTY = { text: '', background: '', hours_per_week: '', weeks: '', goal: '' }
const TOO_SHORT = 'Type at least 2 characters.'

// Only what was filled in.
function toRequest(form) {
  const request = {}
  for (const [name, value] of Object.entries(form)) {
    const filled = value.trim()
    if (filled) request[name] = name === 'hours_per_week' || name === 'weeks' ? Number(filled) : filled
  }
  return request
}

function CarryOnLink({ pathway }) {
  return (
    <p className="mt-8 border border-line border-t-2 border-t-red bg-surface px-4 py-3">
      <span className="mr-2 text-muted">Carry on:</span>
      <Link to={`/p/${pathway.id}`} className="inline-block py-1 font-bold">
        {pathway.title}
      </Link>
    </p>
  )
}

// The newest on this device that didn't fail to build; a failed one is dropped and the next is tried.
function CarryOnDevice({ list }) {
  const [candidate, ...rest] = list
  const failed = usePathway(candidate?.id).data?.status === 'failed'
  useEffect(() => {
    if (failed) forgetPathway(candidate.id)
  }, [failed, candidate?.id])
  if (!candidate) return null
  return failed ? <CarryOnDevice list={rest} /> : <CarryOnLink pathway={candidate} />
}

function CarryOnAccount() {
  const { data } = useQuery({
    queryKey: ['pathways'],
    queryFn: ({ signal }) => api('/api/pathways/', { signal }),
  })
  const latest = data?.find((p) => p.status !== 'failed')
  return latest ? <CarryOnLink pathway={latest} /> : null
}

function CarryOn() {
  const token = useAuthStore((s) => s.token)
  const [stored] = useState(devicePathways)
  return token ? <CarryOnAccount /> : <CarryOnDevice list={stored} />
}

export default function StartPage() {
  const navigate = useNavigate()
  // "Try again" after a failed build brings the form back.
  const [form, setForm] = useState({ ...EMPTY, ...useLocation().state?.form })
  const [short, setShort] = useState(false)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const input = useRef(null)
  const id = useId()

  const set = (name) => (event) => {
    setForm({ ...form, [name]: event.target.value })
    if (name === 'text') setShort(false)
  }

  const submit = async (event) => {
    event.preventDefault()
    setError(null)
    if (form.text.trim().length < 2) {
      setShort(true)
      input.current.focus()
      return
    }
    setBusy(true)
    const request = toRequest(form)
    try {
      const { id: pid } = await api('/api/pathways/', { method: 'POST', body: request })
      if (!useAuthStore.getState().token) rememberPathway(pid, request.text)
      navigate(`/p/${pid}`, { state: { form } })
    } catch (failure) {
      setError(failure.message)
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl wide:pt-10">
      <form onSubmit={submit} noValidate={short}>
        <h1 className="text-[2rem] font-bold tracking-[-0.01em]">
          <label htmlFor={`${id}-text`}>What do you want to learn?</label>
        </h1>
        <div className="mt-4 flex flex-col gap-3 wide:flex-row">
          <input
            ref={input}
            id={`${id}-text`}
            value={form.text}
            onChange={set('text')}
            maxLength={200}
            autoComplete="off"
            aria-invalid={short || undefined}
            aria-describedby={short ? `${id}-short` : undefined}
            className="min-h-12 min-w-0 flex-1 border border-field bg-surface px-4 text-lg aria-invalid:border-red-ink"
          />
          <Button type="submit" disabled={busy} className="min-h-12">
            {busy ? 'Starting…' : 'Build my pathway'}
          </Button>
        </div>
        {short && (
          <p id={`${id}-short`} role="alert" className="mt-2 text-[0.8125rem] font-bold text-red-ink">
            {TOO_SHORT}
          </p>
        )}
        {error && (
          <Notice tone="error" className="mt-4">
            {error}
          </Notice>
        )}

        <div className="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Examples">
          <span className="text-sm text-muted">For example</span>
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => {
                setForm({ ...form, text: example })
                setShort(false)
              }}
              className="min-h-11 border border-line bg-surface px-3 text-sm hover:border-field"
            >
              {example}
            </button>
          ))}
        </div>

        <details className="mt-5" open={Object.keys(EMPTY).some((name) => name !== 'text' && form[name]) || undefined}>
          <summary className="min-h-11 py-2.5 font-bold text-link">Add details</summary>
          <div className="mt-1 grid gap-4 border border-line bg-surface p-4 wide:grid-cols-2">
            <Field
              as="textarea"
              label="What you already know"
              value={form.background}
              onChange={set('background')}
              maxLength={500}
              rows={2}
              className="wide:col-span-2"
            />
            <Field label="Hours a week" type="number" min={1} max={60} value={form.hours_per_week} onChange={set('hours_per_week')} />
            <Field label="Weeks" type="number" min={1} max={104} value={form.weeks} onChange={set('weeks')} />
            <Field label="Goal" value={form.goal} onChange={set('goal')} maxLength={200} className="wide:col-span-2" />
          </div>
        </details>
      </form>
      <CarryOn />
    </div>
  )
}
