// One small client for the Itera API.
import useAuthStore from '../store/authStore'
import { answered, apiBase, whenAwake } from './wake'

const UNREACHABLE = "Can't reach Itera. Check that it's running, then try again."
// A hosted copy isn't the reader's to start.
const UNREACHABLE_HOSTED = "Can't reach Itera. Try again in a minute."
const unreachableMessage = () => (apiBase() ? UNREACHABLE_HOSTED : UNREACHABLE)
const SIGN_IN_PATHS = ['/api/v1/auth/login', '/api/v1/auth/register', '/api/v1/auth/reset']
const GIVE_UP_AFTER_MS = 30_000

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function detailMessage(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg || String(d)).join('. ')
  return null
}

// What `read` makes of the response of a request that worked; anything else is thrown as an ApiError.
// Unless it is a stream, the request is given up after `timeout` (30 seconds), reading the answer included.
export async function request(path, options = {}, read = (response) => response) {
  const { method = 'GET', body, signal, stream = false, timeout = GIVE_UP_AFTER_MS } = options
  const base = apiBase()
  if (base) await whenAwake(signal) // waking a sleeping server doesn't count towards the time
  const limit = new AbortController()
  const giveUp = () => limit.abort()
  if (signal?.aborted) giveUp()
  signal?.addEventListener('abort', giveUp, { once: true })
  const timer = stream ? undefined : setTimeout(giveUp, timeout)
  try {
    return await read(await send(base + path, path, { method, body, signal: limit.signal }))
  } catch (error) {
    // Given up here, not by whoever asked.
    if (limit.signal.aborted && !signal?.aborted) throw new ApiError(0, unreachableMessage())
    throw error
  } finally {
    clearTimeout(timer)
    // A stream is read after this returns, so it must still hear the page give it up.
    if (!stream) signal?.removeEventListener('abort', giveUp)
  }
}

async function send(url, path, { method, body, signal }) {
  const { token } = useAuthStore.getState()
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response
  try {
    response = await fetch(url, {
      method,
      headers,
      signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(0, unreachableMessage())
  }
  if (response.status < 500) answered()
  if (response.ok) return response

  const detail = detailMessage((await response.json().catch(() => null))?.detail)
  const { status } = response
  if (status === 401 && !SIGN_IN_PATHS.includes(path)) {
    // Another tab may have changed the password and been given a new sign-in: take that one up.
    if (token) await useAuthStore.persist.rehydrate()
    // Only if nobody has signed in again since this request left.
    if (token && useAuthStore.getState().token === token) useAuthStore.getState().signOut()
    throw new ApiError(status, 'Your sign-in ended. Sign in again.')
  }
  const unreachable = status === 502 || status === 503 || status === 504
  throw new ApiError(status, detail || (unreachable ? unreachableMessage() : 'Something went wrong. Try again.'))
}

export function api(path, options) {
  return request(path, options, (response) => (response.status === 204 ? null : response.json()))
}
