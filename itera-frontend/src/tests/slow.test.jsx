// A request that gets no answer: ordinary ones give up after 30 seconds, the two streams don't.
import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import { sse } from '../lib/sse'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const UNREACHABLE = "Can't reach Itera. Check that it's running, then try again."

beforeEach(() => useAuthStore.setState({ user: null, token: null }))
afterEach(() => vi.useRealTimers())

const clock = () => vi.useFakeTimers({ shouldAdvanceTime: true })
const pass = (ms) => act(() => vi.advanceTimersByTimeAsync(ms))
const givenUp = (signal) =>
  new Promise((_, reject) => signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError'))))

// Never answers. Like the real fetch, it rejects when the request is given up.
const silent = () => {
  const sent = []
  vi.stubGlobal('fetch', (url, init = {}) => {
    sent.push(init)
    return givenUp(init.signal)
  })
  return sent
}

const watch = (promise) => {
  const seen = {}
  promise.then((value) => (seen.value = value)).catch((error) => (seen.error = error))
  return seen
}

describe('an ordinary request', () => {
  it('gives up after 30 seconds', async () => {
    clock()
    silent()
    const seen = watch(api('/api/x'))
    await pass(29_000)
    expect(seen.error).toBeUndefined()
    await pass(1_500)
    expect(seen.error).toMatchObject({ status: 0, message: UNREACHABLE })
  })

  it('gives up when the answer starts and never ends', async () => {
    clock()
    vi.stubGlobal('fetch', async (url, init) => ({
      ok: true,
      status: 200,
      json: () => givenUp(init.signal),
    }))
    const seen = watch(api('/api/x'))
    await pass(31_000)
    expect(seen.error).toMatchObject({ status: 0, message: UNREACHABLE })
  })

  it('is still given up quietly by the page that asked', async () => {
    silent()
    const page = new AbortController()
    const seen = watch(api('/api/x', { signal: page.signal }))
    page.abort()
    await vi.waitFor(() => expect(seen.error).toMatchObject({ name: 'AbortError' }))
  })
})

describe('a stream', () => {
  it('is not cut off', async () => {
    clock()
    const sent = silent()
    const seen = watch(sse('/api/s').next())
    await pass(10 * 60_000)
    expect(seen.error).toBeUndefined()
    expect(sent[0].signal?.aborted ?? false).toBe(false)
  })
})

describe.each([
  ['/signin', 'login', { Email: 'a@b.co', Password: 'password123' }, 'Sign in', 'Signing in…'],
  ['/signup', 'register', { Email: 'a@b.co', Username: 'amina', Password: 'password123' }, 'Create account', 'Creating your account…'],
  ['/forgot', 'reset', { Email: 'a@b.co', 'Recovery code': 'ABCDE', 'New password': 'password123' }, 'Set new password', 'Setting your password…'],
])('%s with no answer', (page, path, fields, button, busy) => {
  it('says it is still working after 5 seconds, then gives the button back', async () => {
    clock()
    fakeApi()
    const waiting = globalThis.fetch
    vi.stubGlobal('fetch', (url, init = {}) => (url.endsWith(`/auth/${path}`) ? givenUp(init.signal) : waiting(url, init)))
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    renderApp(page)
    for (const [label, value] of Object.entries(fields)) {
      await user.type(await screen.findByLabelText(label, { exact: true }), value)
    }
    await user.click(screen.getByRole('button', { name: button }))
    expect(screen.getByRole('button', { name: busy })).toBeDisabled()
    await pass(5_500)
    expect(screen.getByRole('button', { name: 'Still working…' })).toBeDisabled()
    await pass(25_000)
    expect(await screen.findByRole('alert')).toHaveTextContent(UNREACHABLE)
    expect(screen.getByRole('button', { name: button })).toBeEnabled()
  })
})

it('counts the 30 seconds from when a sleeping server has woken', async () => {
  vi.resetModules()
  vi.stubEnv('VITE_API_URL', 'https://api.example.test')
  clock()
  let up = false
  vi.stubGlobal('fetch', (url, init = {}) => {
    if (!url.endsWith('/api/awake')) return givenUp(init.signal)
    return up ? Promise.resolve(json({ status: 'healthy' })) : Promise.reject(new TypeError('Failed to fetch'))
  })
  const fresh = (await import('../lib/api')).api
  const seen = watch(fresh('/api/x'))
  await pass(120_000)
  expect(seen.error).toBeUndefined()
  up = true
  await pass(29_000)
  expect(seen.error).toBeUndefined()
  await pass(5_000)
  expect(seen.error).toMatchObject({ message: "Can't reach Itera. Try again in a minute." })
  vi.unstubAllEnvs()
})
