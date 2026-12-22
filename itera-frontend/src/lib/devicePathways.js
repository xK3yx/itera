// Pathways made signed out, newest first. The server keeps at most 50 per claim.
import { read, write } from './storage'

const KEY = 'itera-pathways'

export const devicePathways = () => read(KEY, [])

export function rememberPathway(id, title) {
  const rest = devicePathways().filter((p) => p.id !== id)
  write(KEY, [{ id, title, created_at: new Date().toISOString() }, ...rest].slice(0, 50))
}

export function forgetPathway(id) {
  write(KEY, devicePathways().filter((p) => p.id !== id))
}
