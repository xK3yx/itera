import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import { sse } from '../lib/sse'
import useAuthStore from '../store/authStore'
import { fakeApi, json, stream } from './fakeApi'

beforeEach(() => useAuthStore.setState({ user: null, token: null }))

describe('api', () => {
  it('sends the body and the token and returns the JSON', async () => {
    useAuthStore.setState({ token: 'tok' })
    const server = fakeApi({ 'POST /api/things': json({ id: 'a' }, 201) })
    expect(await api('/api/things', { method: 'POST', body: { n: 1 } })).toEqual({ id: 'a' })
    const [call] = server.calls
    expect(call.headers.get('Authorization')).toBe('Bearer tok')
    expect(call.headers.get('Content-Type')).toBe('application/json')
    expect(call.body).toEqual({ n: 1 })
  })

  it('sends no token when signed out, and reads an empty 204', async () => {
    const server = fakeApi({ 'DELETE /api/things': json(null, 204) })
    expect(await api('/api/things', { method: 'DELETE' })).toBeNull()
    expect(server.calls[0].headers.has('Authorization')).toBe(false)
  })

  it('turns a detail string into the message', async () => {
    fakeApi({ 'GET /api/x': json({ detail: 'Pathway not found' }, 404) })
    await expect(api('/api/x')).rejects.toMatchObject({ status: 404, message: 'Pathway not found' })
  })

  it('joins a detail list into the message', async () => {
    fakeApi({ 'GET /api/x': json({ detail: [{ msg: 'Too short' }, { msg: 'Too long' }] }, 422) })
    await expect(api('/api/x')).rejects.toMatchObject({ message: 'Too short. Too long' })
  })

  it("says it can't reach Itera when the request never arrives", async () => {
    vi.stubGlobal('fetch', async () => {
      throw new TypeError('Failed to fetch')
    })
    await expect(api('/api/x')).rejects.toMatchObject({
      status: 0,
      message: "Can't reach Itera. Check that it's running, then try again.",
    })
  })

  it('says the same when the web server answers for a backend that is down', async () => {
    fakeApi({ 'GET /api/x': () => new Response('<html>Bad gateway</html>', { status: 502 }) })
    await expect(api('/api/x')).rejects.toMatchObject({ status: 502, message: expect.stringMatching(/Can't reach/) })
  })

  it('clears the token on a 401', async () => {
    useAuthStore.setState({ token: 'old', user: { username: 'a' } })
    fakeApi({ 'GET /api/x': json({ detail: 'Could not validate credentials' }, 401) })
    await expect(api('/api/x')).rejects.toMatchObject({ status: 401, message: 'Your sign-in ended. Sign in again.' })
    expect(useAuthStore.getState()).toMatchObject({ token: null, user: null })
  })

  it('keeps the message and the token when signing in is refused', async () => {
    useAuthStore.setState({ token: 'other' })
    fakeApi({ 'POST /api/v1/auth/login': json({ detail: 'Incorrect email or password' }, 401) })
    await expect(api('/api/v1/auth/login', { method: 'POST', body: {} })).rejects.toMatchObject({
      message: 'Incorrect email or password',
    })
    expect(useAuthStore.getState().token).toBe('other')
  })
})

describe('sse', () => {
  async function collect(chunks) {
    const events = stream()
    fakeApi({ 'GET /api/s': () => events.response })
    chunks.forEach(events.send)
    events.close()
    const seen = []
    for await (const event of sse('/api/s')) seen.push(event)
    return seen
  }

  it('joins an event split across two chunks', async () => {
    expect(await collect(['event: step\ndata: {"ty', 'pe":"step","n":1}\n\n'])).toEqual([{ type: 'step', n: 1 }])
  })

  it('reads two events from one chunk', async () => {
    expect(await collect(['event: a\ndata: {"n":1}\n\nevent: b\ndata: {"n":2}\n\n'])).toEqual([
      { type: 'a', n: 1 },
      { type: 'b', n: 2 },
    ])
  })

  it('ignores comment lines', async () => {
    expect(await collect([': ping\n\n', 'event: done\ndata: {"type":"done"}\n\n'])).toEqual([{ type: 'done' }])
  })

  it('throws the API message when the stream is refused', async () => {
    fakeApi({ 'GET /api/s': json({ detail: 'Pathway not found' }, 404) })
    await expect(sse('/api/s').next()).rejects.toMatchObject({ status: 404, message: 'Pathway not found' })
  })
})
