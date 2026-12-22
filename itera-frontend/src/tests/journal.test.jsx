import { screen, waitFor, within } from '@testing-library/react'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const entry = (id, created_at, fields) => ({
  id, created_at, pathway_id: 'abc', pathway_title: 'CS50P', step_position: 1, step_title: 'Loops',
  text: `words ${id}`, built: null, mark: 'got', feedback: null, key_points: ['for repeats', 'break leaves'], ...fields,
})
const page = (entries, next_before = null) => ({ months: entries.length ? [{ month: 'utc', entries }] : [], next_before })

function serve(journal) {
  return fakeApi({
    'GET /api/progress/journal': journal,
    'GET /api/pathways/': json([{ id: 'abc', title: 'CS50P' }, { id: 'def', title: 'Data analyst' }]),
    'GET /api/progress/review/due': json({ due: [], total_due: 0, boxes: [] }),
  })
}

const zone = globalThis.process.env.TZ
beforeAll(() => (globalThis.process.env.TZ = 'Asia/Dhaka'))
afterAll(() => (globalThis.process.env.TZ = zone))
beforeEach(() => useAuthStore.setState({ token: 't', user: { username: 'amina' } }))

const month = (name) => screen.findByRole('region', { name })
const entries = (region) => within(region).getAllByRole('article')

describe('the journal', () => {
  it('lists the entries under months in the learner’s own time zone, newest first', async () => {
    serve(json(page([
      entry('b', '2026-12-31T20:00:00+00:00', { built: 'a times table', mark: 'partly', text: 'line one\nline two' }),
      entry('a', '2026-12-30T08:00:00+00:00'),
    ])))
    renderApp('/journal')
    const january = await month('January 2027')
    expect(screen.getAllByRole('region').map((r) => within(r).getByRole('heading', { level: 2 }).textContent)).toEqual(
      ['January 2027', 'December 2026'],
    )
    const [first] = entries(january)
    expect(first).toHaveTextContent('1 January 2027')
    expect(first).toHaveTextContent('Loops')
    expect(first).toHaveTextContent('line one line two')
    expect(first).toHaveTextContent('What I built')
    expect(first).toHaveTextContent('a times table')
    expect(first).toHaveTextContent('Self-check: Partly')
    expect(within(first).getByRole('link', { name: 'CS50P' })).toHaveAttribute('href', '/p/abc/step/1')
    expect(within(first).queryByText('Show feedback')).not.toBeInTheDocument()
  })

  it('keeps feedback behind "Show feedback", in words', async () => {
    serve(json(page([entry('a', '2026-12-20T08:00:00+00:00', { feedback: { covered: [0], missed: [1], advice: 'Revisit break.' } })])))
    const { user } = renderApp('/journal')
    const [shown] = entries(await month('December 2026'))
    const summary = within(shown).getByText('Show feedback')
    expect(summary.closest('details')).not.toHaveAttribute('open')
    await user.click(summary)
    expect(summary.closest('details')).toHaveAttribute('open')
    expect(shown).toHaveTextContent('Covered: for repeats')
    expect(shown).toHaveTextContent('Missed: break leaves')
    expect(shown).toHaveTextContent('Revisit break.')
    await waitFor(() => expect(summary).toHaveTextContent('Hide feedback'))
    await user.click(summary)
    await waitFor(() => expect(summary).toHaveTextContent('Show feedback'))
  })

  it('keeps the pathway filter in the address', async () => {
    const api = serve((call) => json(page([entry(call.query.get('pathway') ?? 'all', '2026-12-20T08:00:00+00:00')])))
    const { user, location } = renderApp('/journal?pathway=def')
    expect(await screen.findByText('words def')).toBeInTheDocument()
    const filter = screen.getByRole('combobox', { name: 'Pathway' })
    await waitFor(() => expect(filter).toHaveDisplayValue('Data analyst'))

    await user.selectOptions(filter, 'CS50P')
    expect(await screen.findByText('words abc')).toBeInTheDocument()
    expect(location.search).toBe('?pathway=abc')
    await user.selectOptions(filter, 'All pathways')
    expect(await screen.findByText('words all')).toBeInTheDocument()
    expect(location.search).toBe('')
    expect(api.of('GET', '/api/progress/journal').at(-1).query.has('pathway')).toBe(false)
  })

  it('appends older entries without repeats, joining a month split across two pages', async () => {
    const cut = '2026-12-10T08:00:00+00:00'
    const api = serve((call) =>
      json(call.query.get('before')
        ? page([entry('b', cut), entry('c', '2026-12-02T08:00:00+00:00'), entry('d', '2026-11-02T08:00:00+00:00')])
        : page([entry('a', '2026-12-20T08:00:00+00:00'), entry('b', cut)], cut)),
    )
    const { user } = renderApp('/journal')
    await month('December 2026')
    await user.click(screen.getByRole('button', { name: 'Show older' }))
    await month('November 2026')
    expect(entries(await month('December 2026')).map((e) => e.textContent.match(/words \w/)[0])).toEqual(
      ['words a', 'words b', 'words c'],
    )
    expect(api.of('GET', '/api/progress/journal').at(-1).query.get('before')).toBe(cut)
    expect(screen.queryByRole('button', { name: 'Show older' })).not.toBeInTheDocument()
  })

  it('says how it fills when there is nothing yet', async () => {
    serve(json(page([])))
    renderApp('/journal')
    expect(await screen.findByText('Your journal fills up as you recall steps.')).toBeInTheDocument()
  })

  it('asks a signed-out visitor to sign in', async () => {
    useAuthStore.setState({ token: null, user: null })
    serve(json(page([])))
    const { location } = renderApp('/journal')
    await waitFor(() => expect(location.pathname).toBe('/signin'))
    expect(location.search).toBe('?next=%2Fjournal')
  })
})
