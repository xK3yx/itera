// A hosted copy: the site is on one address, the API on another, and the API sleeps when idle.
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fakeApi, json } from './fakeApi'

const API = 'https://api.example.test'
const HEALTH = `GET ${API}/api/awake`
const NOTICE = 'Waking up Itera. This takes about a minute.'
const NOTE =
  'This is a free hosted copy. Your account, pathways and notes are stored online, and text you send to the AI goes to Groq.'
const healthy = () => json({ status: 'healthy' })

// The modules remember whether the API has answered, so every test starts with fresh ones.
beforeEach(() => vi.resetModules())
afterEach(() => {
  vi.unstubAllEnvs()
  vi.useRealTimers()
})

const hosted = () => vi.stubEnv('VITE_API_URL', `${API}/`)
const load = async () => ({
  ...(await import('../lib/api')),
  ...(await import('../lib/sse')),
  WakeNotice: (await import('../ui/WakeNotice')).default,
})
const pass = (ms) => act(() => vi.advanceTimersByTimeAsync(ms))

// An API that answers nothing until it is woken.
function sleepy(routes = {}) {
  const host = { up: false }
  const down = () => {
    if (!host.up) throw new TypeError('Failed to fetch')
    return healthy()
  }
  return { host, server: fakeApi({ [HEALTH]: down, ...routes }) }
}

describe('at home, with no VITE_API_URL', () => {
  it('asks the same address, with no health check', async () => {
    const server = fakeApi({ 'GET /api/x': json({ n: 1 }) })
    const { api } = await load()
    expect(await api('/api/x')).toEqual({ n: 1 })
    expect(server.calls.map((c) => c.path)).toEqual(['/api/x'])
  })

  it('keeps its own unreachable message', async () => {
    vi.stubGlobal('fetch', async () => {
      throw new TypeError('Failed to fetch')
    })
    const { api } = await load()
    await expect(api('/api/x')).rejects.toMatchObject({
      message: "Can't reach Itera. Check that it's running, then try again.",
    })
  })
})

describe('hosted', () => {
  it('sends requests and streams to VITE_API_URL', async () => {
    hosted()
    const server = fakeApi({
      [HEALTH]: healthy,
      [`GET ${API}/api/x`]: json({ n: 1 }),
      [`GET ${API}/api/s`]: () => new Response('event: done\ndata: {}\n\n'),
    })
    const { api, sse } = await load()
    expect(await api('/api/x')).toEqual({ n: 1 })
    const events = []
    for await (const event of sse('/api/s')) events.push(event.type)
    expect(events).toEqual(['done'])
    expect(server.calls.map((c) => c.path)).toEqual([`${API}/api/awake`, `${API}/api/x`, `${API}/api/s`])
  })

  it('holds a request until the API answers instead of failing it', async () => {
    hosted()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { host, server } = sleepy({ [`GET ${API}/api/x`]: json({ n: 1 }) })
    const { api } = await load()
    let got
    api('/api/x').then((body) => (got = body))
    await pass(120_000)
    expect(got).toBeUndefined()
    expect(server.of('GET', `${API}/api/x`)).toHaveLength(0)
    host.up = true
    await pass(5_000)
    expect(got).toEqual({ n: 1 })
  })

  it("is not fooled by a host's own starting page", async () => {
    hosted()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const server = fakeApi({ [HEALTH]: () => new Response('<h1>Starting</h1>'), [`GET ${API}/api/x`]: json({}) })
    const { api } = await load()
    api('/api/x')
    await pass(10_000)
    expect(server.of('GET', `${API}/api/x`)).toHaveLength(0)
  })

  it('lets a request that is given up stop waiting', async () => {
    hosted()
    sleepy()
    const { api } = await load()
    const controller = new AbortController()
    const waiting = api('/api/x', { signal: controller.signal })
    controller.abort()
    await expect(waiting).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('says it is waking after 3 seconds, and stops saying so when the API answers', async () => {
    hosted()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { host } = sleepy()
    const { WakeNotice } = await load()
    render(<WakeNotice />)
    await pass(2_500)
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
    await pass(1_000)
    expect(screen.getByRole('status')).toHaveTextContent(NOTICE)
    host.up = true
    await pass(5_000)
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
  })

  it('says nothing when the API answers at once', async () => {
    hosted()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    fakeApi({ [HEALTH]: healthy })
    const { WakeNotice } = await load()
    render(<WakeNotice />)
    await pass(10_000)
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
  })

  it('offers Try again after 90 seconds, which asks straight away', async () => {
    hosted()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { server } = sleepy()
    const { WakeNotice } = await load()
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    render(<WakeNotice />)
    await pass(85_000)
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
    await pass(6_000)
    const before = server.calls.length
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(server.calls.length).toBe(before + 1)
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(NOTICE)
  })

  it('checks again before a request only after 10 idle minutes', async () => {
    hosted()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const server = fakeApi({ [HEALTH]: healthy, [`GET ${API}/api/x`]: json({}) })
    const { api } = await load()
    await api('/api/x')
    await pass(9 * 60_000)
    await api('/api/x')
    expect(server.of('GET', `${API}/api/awake`)).toHaveLength(1)
    await pass(9 * 60_000) // 9 minutes since the last answer: still awake
    await api('/api/x')
    expect(server.of('GET', `${API}/api/awake`)).toHaveLength(1)
    await pass(11 * 60_000)
    await api('/api/x')
    expect(server.of('GET', `${API}/api/awake`)).toHaveLength(2)
  })

  it('asks for a minute when the API cannot be reached', async () => {
    hosted()
    fakeApi({ [HEALTH]: healthy, [`GET ${API}/api/x`]: () => json(null, 502) })
    const { api } = await load()
    await expect(api('/api/x')).rejects.toMatchObject({ message: "Can't reach Itera. Try again in a minute." })
  })

  it('shows the pages while it waits, with the notice, and one line on the sign-up page', async () => {
    hosted()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    sleepy()
    const { renderApp } = await import('./render')
    renderApp('/signup')
    expect(await screen.findByRole('heading', { name: 'Create your account' })).toBeInTheDocument()
    expect(screen.getByText(NOTE)).toBeInTheDocument()
    await pass(3_500)
    expect(screen.getByText(NOTICE)).toBeInTheDocument()
  })
})

it('says nothing about a hosted copy at home', async () => {
  fakeApi()
  const { renderApp } = await import('./render')
  renderApp('/signup')
  expect(await screen.findByRole('heading', { name: 'Create your account' })).toBeInTheDocument()
  expect(screen.queryByText(NOTE)).not.toBeInTheDocument()
})
