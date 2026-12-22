// Pathways made and ticks set before signing in follow the learner into their account.
import { api } from '../../lib/api'
import { read, write } from '../../lib/storage'

export async function claimLocal() {
  const ids = read('itera-pathways', []).map((p) => p.id)
  if (!ids.length) return
  try {
    const { claimed } = await api('/api/pathways/claim', { method: 'POST', body: { ids: ids.slice(0, 50) } })
    const checks = read('itera-checks', {})
    const done = new Set(claimed)
    // Every stored pathway with ticks is tried: one claimed last time may still have ticks waiting.
    // The server only accepts them for a pathway this learner owns.
    for (const id of ids.filter((id) => checks[id])) {
      try {
        await api(`/api/progress/pathways/${id}/checks/import`, { method: 'POST', body: { steps: checks[id] } })
        done.add(id)
      } catch {
        done.delete(id) // kept, ticks and all, for the next sign-in
      }
    }
    // Read again: something may have been added while we were away.
    write('itera-pathways', read('itera-pathways', []).filter((p) => !done.has(p.id)))
    write('itera-checks', Object.fromEntries(Object.entries(read('itera-checks', {})).filter(([id]) => !done.has(id))))
  } catch {
    // Signing in matters more. The ids stay for next time.
  }
}
