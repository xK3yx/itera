// One small client for the Itera API.
import useAuthStore from '../store/authStore'

const UNREACHABLE = "Can't reach Itera. Check that it's running, then try again."
const SIGN_IN_PATHS = ['/api/v1/auth/login', '/api/v1/auth/register']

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

// The response of a request that worked; anything else is thrown as an ApiError.
export async function request(path, { method = 'GET', body, signal } = {}) {
  const { token } = useAuthStore.getState()
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response
  try {
    response = await fetch(path, {
      method,
      headers,
      signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(0, UNREACHABLE)
  }
  if (response.ok) return response

  const detail = detailMessage((await response.json().catch(() => null))?.detail)
  const { status } = response
  if (status === 401 && !SIGN_IN_PATHS.includes(path)) {
    // Only if nobody has signed in again since this request left.
    if (token && useAuthStore.getState().token === token) useAuthStore.getState().signOut()
    throw new ApiError(status, 'Your sign-in ended. Sign in again.')
  }
  const unreachable = status === 502 || status === 503 || status === 504
  throw new ApiError(status, detail || (unreachable ? UNREACHABLE : 'Something went wrong. Try again.'))
}

export async function api(path, options) {
  const response = await request(path, options)
  return response.status === 204 ? null : response.json()
}
