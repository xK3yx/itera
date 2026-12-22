import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { endOfToday } from '../lib/dates'
import { read, write } from '../lib/storage'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

beforeEach(() => useAuthStore.setState({ user: null, token: null }))

const signIn = () => useAuthStore.setState({ token: 't', user: { username: 'amina' } })
const row = (id, title, fields) => ({
  id, title, skill: title, kind: 'anchored', status: 'ready', created_at: '2020-12-20T10:00:00Z',
  step_count: 10, recalled: 0, learned: 0, due: 0, ...fields,
})
const rows = [
  row('py', 'Python', { recalled: 3, learned: 1, due: 2 }),
  row('la', 'Linear Algebra'),
  row('wc', 'Watercolour', { status: 'building', step_count: 2 }),
  row('br', 'Bookkeeping', { status: 'failed', step_count: 0 }),
]
const items = async () => within(await screen.findByRole('list', { name: 'Your pathways' })).getAllByRole('listitem')

describe('signed in', () => {
  it('shows the counts in words, and says which are building or failed', async () => {
    signIn()
    fakeApi({ 'GET /api/pathways/': json(rows) })
    renderApp('/pathways')
    const [python, algebra, watercolour, bookkeeping] = await items()
    expect(within(python).getByRole('link', { name: 'Python' })).toHaveAttribute('href', '/p/py')
    expect(python).toHaveTextContent('3 of 10 recalled, 1 learned')
    expect(python).toHaveTextContent('2 due')
    expect(python).toHaveTextContent('Made on 20 December 2020')
    expect(algebra).toHaveTextContent('0 of 10 recalled, 0 learned')
    expect(algebra).not.toHaveTextContent('due')
    expect(watercolour).toHaveTextContent('Still building')
    expect(watercolour).not.toHaveTextContent('recalled')
    expect(bookkeeping).toHaveTextContent("Couldn't be built")
  })

  it('asks for cards due by the end of the day, as the review box does', async () => {
    signIn()
    const api = fakeApi({ 'GET /api/pathways/': json(rows) })
    renderApp('/pathways')
    await items()
    expect(api.of('GET', '/api/pathways/')[0].query.get('by')).toBe(endOfToday())
  })

  it('asks before deleting, and Keep it keeps it', async () => {
    signIn()
    let saved = rows.slice(0, 2)
    const api = fakeApi({
      'GET /api/pathways/': () => json(saved),
      'DELETE /api/pathways/py': () => {
        saved = saved.slice(1)
        return json(null, 204)
      },
    })
    const { user } = renderApp('/pathways')
    const first = (await items())[0]
    const remove = within(first).getByRole('button', { name: 'Delete Python' })
    await user.click(remove)
    expect(first).toHaveTextContent('Its journal entries are deleted too.')
    const keep = within(first).getByRole('button', { name: 'Keep it' })
    expect(keep).toHaveFocus()
    await user.click(keep)
    expect(within(first).getByRole('button', { name: 'Delete Python' })).toHaveFocus()
    expect(api.of('DELETE', '/api/pathways/py')).toHaveLength(0)

    await user.click(within(first).getByRole('button', { name: 'Delete Python' }))
    await user.click(within(first).getByRole('button', { name: 'Delete pathway' }))
    await waitFor(() => expect(screen.queryByRole('link', { name: 'Python' })).not.toBeInTheDocument())
    expect(screen.getByRole('link', { name: 'Linear Algebra' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveFocus()
  })

  it('keeps the row and says why when deleting fails', async () => {
    signIn()
    fakeApi({ 'GET /api/pathways/': json(rows.slice(0, 1)), 'DELETE /api/pathways/py': json({ detail: 'Database is down.' }, 500) })
    const { user } = renderApp('/pathways')
    await user.click(await screen.findByRole('button', { name: 'Delete Python' }))
    await user.click(screen.getByRole('button', { name: 'Delete pathway' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is down.')
    expect(screen.getByRole('link', { name: 'Python' })).toBeInTheDocument()
  })

  it('points at the start when there is none', async () => {
    signIn()
    fakeApi({ 'GET /api/pathways/': json([]) })
    renderApp('/pathways')
    expect(await screen.findByText('No pathways yet.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Start one' })).toHaveAttribute('href', '/')
  })

  it('offers to try again when the list cannot be loaded', async () => {
    signIn()
    fakeApi({ 'GET /api/pathways/': json({ detail: 'Database is down.' }, 422) })
    renderApp('/pathways')
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is down.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})

describe('signed out', () => {
  const stored = [
    { id: 'py', title: 'Python', created_at: '2020-12-20T10:00:00Z' },
    { id: 'bad', title: 'Broken', created_at: '2020-12-19T10:00:00Z' },
    { id: 'wc', title: 'Watercolour', created_at: '2020-12-18T10:00:00Z' },
  ]
  const one = (status) => json({ status, steps: [], books: [] })

  it("lists what this device remembers, without the ones that failed", async () => {
    write('itera-pathways', stored)
    const api = fakeApi({
      'GET /api/pathways/py': one('ready'),
      'GET /api/pathways/bad': one('failed'),
      'GET /api/pathways/wc': one('building'),
    })
    renderApp('/pathways')
    expect(screen.getByRole('link', { name: 'Sign in to keep them.' }).closest('p')).toHaveTextContent('Saved on this device only. Sign in to keep them.')
    await waitFor(() => expect(screen.queryByRole('link', { name: 'Broken' })).not.toBeInTheDocument())
    const [python, watercolour] = await items()
    expect(python).toHaveTextContent('Made on 20 December 2020')
    await waitFor(() => expect(watercolour).toHaveTextContent('Still building'))
    expect(read('itera-pathways', []).map((p) => p.id)).toEqual(['py', 'wc'])
    expect(screen.queryByRole('button', { name: /Delete/ })).not.toBeInTheDocument()
    expect(api.of('GET', '/api/pathways/')).toHaveLength(0)
  })

  it('points at the start when the device remembers none', () => {
    fakeApi()
    renderApp('/pathways')
    expect(screen.getByText('No pathways yet.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Start one' })).toHaveAttribute('href', '/')
  })
})
