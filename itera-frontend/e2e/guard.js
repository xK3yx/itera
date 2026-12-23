// The browser scripts make accounts and write to the database, so they never run against the owner's Itera.

const LOCAL = /^(localhost|127\.0\.0\.1|\[::1\]|.*\.localhost)$/

/** Why the run must not start, or null. `projectsAt(port)` lists the compose projects publishing a local port. */
export function refusal({ ITERA_URL: url, ITERA_PROJECT: project }, projectsAt) {
  if (!url) {
    return 'Set ITERA_URL to the stack to test. It is not guessed: http://localhost:8080 is where your own Itera runs.'
  }
  const { hostname, port, protocol } = new URL(url)
  const answering = LOCAL.test(hostname) ? projectsAt(port || (protocol === 'https:' ? '443' : '80')) : []
  if (project === 'itera' || answering.includes('itera')) {
    return 'The compose project "itera" holds your real account. Start a separate project and point ITERA_URL and ITERA_PROJECT at it.'
  }
  return null
}
