// The running docker compose stack, as the browser scripts see it. Nothing here starts or stops it.
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { refusal } from './guard.js'

const why = refusal(process.env, (port) =>
  execFileSync('docker', ['ps', '--filter', `publish=${port}`, '--format', '{{.Label "com.docker.compose.project"}}'], {
    encoding: 'utf8',
  }).split(/\s+/),
)
if (why) throw new Error(why)

export const BASE = process.env.ITERA_URL.replace(/\/$/, '')
export const PROJECT = process.env.ITERA_PROJECT || 'itera-p4'
const ROOT = fileURLToPath(new URL('../..', import.meta.url))

export async function api(path, { token, method = 'GET', body } = {}) {
  const response = await fetch(BASE + path, {
    method: body ? 'POST' : method,
    headers: {
      'Content-Type': 'application/json',
      ...(token && { Authorization: `Bearer ${token}` }),
    },
    body: body && JSON.stringify(body),
  })
  if (!response.ok) throw new Error(`${path}: ${response.status} ${await response.text()}`)
  return response.status === 204 ? null : response.json()
}

// A course pathway: built from the catalogue, so it needs no video searches.
export async function build(text, token) {
  const { id } = await api('/api/pathways/', { token, body: { text } })
  await (await fetch(`${BASE}/api/pathways/${id}/stream`)).text() // ends when the build does
  return api(`/api/pathways/${id}`, { token })
}

export function sql(statement) {
  return execFileSync(
    'docker',
    ['compose', '-p', PROJECT, 'exec', '-T', 'db', 'sh', '-c', 'psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$0"', statement],
    { cwd: ROOT, encoding: 'utf8' },
  )
}
