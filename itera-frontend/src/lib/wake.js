// A free host puts the API to sleep when idle. On a hosted copy (VITE_API_URL set) requests wait until
// /api/awake answers, and the site says so if that takes long. At home none of this runs. It isn't
// /health, because ad blockers (EasyPrivacy, so Brave too) block "onrender.com/health".
import { create } from 'zustand'

const NOTICE_AFTER_MS = 3_000
const RETRY_MS = 3_000
const PING_LIMIT_MS = 30_000 // a host may hold a request while it starts
const LATE_AFTER_MS = 90_000
const IDLE_MS = 10 * 60_000

/** Where the API is: empty means the site's own address. */
export const apiBase = () => (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '')

/** 'quiet', 'waking' (say so) or 'late' (and offer to try again). */
export const useWake = create(() => ({ status: 'quiet' }))

let heard = null // when the API last answered
let check = null // the one under way

export function answered() {
  heard = Date.now()
}

async function healthy() {
  const controller = new AbortController()
  const limit = setTimeout(() => controller.abort(), PING_LIMIT_MS)
  try {
    const response = await fetch(`${apiBase()}/api/awake`, { cache: 'no-store', signal: controller.signal })
    // A host may answer 200 with its own "starting" page: wait for the API itself.
    return response.ok && (await response.json()).status === 'healthy'
  } catch {
    return false
  } finally {
    clearTimeout(limit)
  }
}

function begin() {
  let done, retry, notice, late
  let asking = false
  const ready = new Promise((resolve) => (done = resolve))

  async function ping() {
    clearTimeout(retry)
    if (asking) return
    asking = true
    const up = await healthy()
    asking = false
    if (!up) {
      retry = setTimeout(ping, RETRY_MS)
      return
    }
    clearTimeout(notice)
    clearTimeout(late)
    check = null
    answered()
    useWake.setState({ status: 'quiet' })
    done()
  }

  const waitForLate = () => (late = setTimeout(() => useWake.setState({ status: 'late' }), LATE_AFTER_MS))
  const again = () => {
    useWake.setState({ status: 'waking' })
    clearTimeout(late)
    waitForLate()
    ping()
  }

  notice = setTimeout(() => useWake.setState({ status: 'waking' }), NOTICE_AFTER_MS)
  waitForLate()
  ping()
  return { ready, again }
}

export const tryAgain = () => check?.again()

/** Resolves once the API is taken to be awake. Rejects only when `signal` gives the request up. */
export function whenAwake(signal) {
  if (!check && heard !== null && Date.now() - heard < IDLE_MS) return Promise.resolve()
  check ||= begin()
  const { ready } = check
  if (!signal) return ready
  return new Promise((resolve, reject) => {
    const giveUp = () => reject(new DOMException('The request was given up', 'AbortError'))
    if (signal.aborted) return giveUp()
    signal.addEventListener('abort', giveUp, { once: true })
    ready.then(() => {
      signal.removeEventListener('abort', giveUp)
      resolve()
    })
  })
}
