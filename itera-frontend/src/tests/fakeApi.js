// The backend, as far as the screens can tell: a table of routes behind `fetch`.
import { vi } from 'vitest'

export const json = (body, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

// A server-sent event stream the test drives by hand.
export function stream() {
  let controller
  const body = new ReadableStream({ start: (c) => (controller = c) })
  const send = (text) => controller.enqueue(new TextEncoder().encode(text))
  return {
    response: new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }),
    send,
    event: (type, data = {}) => send(`event: ${type}\ndata: ${JSON.stringify({ type, ...data })}\n\n`),
    close: () => controller.close(),
    drop: () => controller.error(new TypeError('network error')),
  }
}

// routes: { 'GET /api/x': response | (call) => response }. Query strings are ignored when matching.
export function fakeApi(routes = {}) {
  const calls = []
  vi.stubGlobal('fetch', async (url, init = {}) => {
    const method = init.method || 'GET'
    const [path, query = ''] = url.split('?')
    const call = {
      method,
      path,
      query: new URLSearchParams(query),
      body: init.body ? JSON.parse(init.body) : undefined,
      headers: new Headers(init.headers),
    }
    calls.push(call)
    const route = routes[`${method} ${path}`]
    if (!route) return json({ detail: `No fake for ${method} ${path}` }, 404)
    const answer = typeof route === 'function' ? await route(call) : route
    return answer.bodyUsed || answer.headers.get('Content-Type') === 'text/event-stream' ? answer : answer.clone()
  })
  return { calls, of: (method, path) => calls.filter((c) => c.method === method && c.path === path) }
}
