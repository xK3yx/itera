import { act, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import useAuthStore from '../store/authStore'
import { fakeApi, json, stream } from './fakeApi'
import { renderApp } from './render'

const step = (position, title = `Topic ${position}`) => ({
  id: `s${position}`, position, title, goal: `Goal of ${title}`, hours: 3, book: null, resources: [], problem_sets: [], key_points: [],
})
const pathway = (fields) =>
  json({ id: 'abc', skill: 'watercolour', title: 'Watercolour', status: 'building', steps: [], books: [], before_you_start: [], formal_route: null, owned_by_me: false, progress: null, ...fields })

beforeEach(() => useAuthStore.setState({ user: null, token: null }))
afterEach(() => vi.useRealTimers())

const cards = () => screen.queryAllByRole('article').map((card) => within(card).getByRole('heading').textContent)
const emit = (source, ...events) => act(async () => events.forEach(([type, data]) => source.event(type, data)))

describe('building', () => {
  it('shows cards in order as they arrive, then the pathway when done', async () => {
    const source = stream()
    let ready = false
    fakeApi({
      'GET /api/pathways/abc': () => pathway(ready ? { status: 'ready', steps: [step(1), step(2), step(3)] } : {}),
      'GET /api/pathways/abc/stream': () => source.response,
    })
    renderApp('/p/abc')
    expect(await screen.findByRole('heading', { level: 1, name: 'Watercolour' })).toBeInTheDocument()
    expect(screen.getByText('No cards yet')).toBeInTheDocument()

    await emit(source, ['step', { step: step(2) }], ['step', { step: step(1) }])
    await waitFor(() => expect(cards()).toEqual(['Topic 1', 'Topic 2']))
    await emit(source, ['step', { step: step(3) }])
    await waitFor(() => expect(cards()).toEqual(['Topic 1', 'Topic 2', 'Topic 3']))
    expect(screen.getByText('3 cards so far')).toBeInTheDocument()

    ready = true
    await emit(source, ['done'])
    expect(await screen.findByRole('navigation', { name: 'Steps' })).toBeInTheDocument()
  })

  // Review Focus 2: a refresh, or the link on another device, mid-build.
  it('picks up the saved cards, carries on, and reconnects without repeating them', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const sources = [stream(), stream()]
    let connections = 0
    let saved = [step(1), step(2), step(3)]
    const api = fakeApi({
      'GET /api/pathways/abc': () => pathway({ steps: saved }),
      'GET /api/pathways/abc/stream': () => sources[connections++].response,
    })
    renderApp('/p/abc')
    await waitFor(() => expect(cards()).toEqual(['Topic 1', 'Topic 2', 'Topic 3']))

    await emit(sources[0], ...saved.map((s) => ['step', { step: s }]), ['step', { step: step(4) }])
    await waitFor(() => expect(cards()).toHaveLength(4))

    saved = [...saved, step(4)]
    await act(async () => sources[0].drop())
    await act(() => vi.advanceTimersByTimeAsync(2000))
    await waitFor(() => expect(connections).toBe(2))
    expect(api.of('GET', '/api/pathways/abc').length).toBeGreaterThan(1)

    await emit(sources[1], ...saved.map((s) => ['step', { step: s }]), ['step', { step: step(5) }])
    await waitFor(() => expect(cards()).toEqual(['Topic 1', 'Topic 2', 'Topic 3', 'Topic 4', 'Topic 5']))
  })

  it('offers a reload after five reconnects', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = fakeApi({
      'GET /api/pathways/abc': () => pathway({ steps: [step(1)] }),
      'GET /api/pathways/abc/stream': () => new Response('', { headers: { 'Content-Type': 'text/event-stream' } }),
    })
    renderApp('/p/abc')
    await act(() => vi.advanceTimersByTimeAsync(20_000))
    expect(await screen.findByRole('button', { name: 'Reload' })).toBeInTheDocument()
    expect(api.of('GET', '/api/pathways/abc/stream')).toHaveLength(6)
    expect(cards()).toEqual(['Topic 1'])
  })

  it('adds books that arrive late', async () => {
    const source = stream()
    fakeApi({
      'GET /api/pathways/abc': () => pathway({ status: 'ready', books_pending: true, steps: [step(1)] }),
      'GET /api/pathways/abc/stream': () => source.response,
    })
    const { client } = renderApp('/p/abc')
    await screen.findByRole('heading', { level: 1, name: 'Watercolour' })
    const book = { work_key: '/works/1', title: 'Painting', authors: [] }
    await emit(source, ['books', { books: [book], step_books: { 1: book } }])
    await waitFor(() => expect(client.getQueryData(['pathway', 'abc']).books).toEqual([book]))
    expect(client.getQueryData(['pathway', 'abc'])).toMatchObject({ books_pending: false, steps: [{ book }] })
  })
})

describe('a build that fails', () => {
  it("shows the API's message, and Try again keeps what was typed", async () => {
    const source = stream()
    fakeApi({
      'POST /api/pathways/': json({ id: 'abc', status: 'building' }, 201),
      'GET /api/pathways/abc': () => pathway({ steps: [] }),
      'GET /api/pathways/abc/stream': () => source.response,
    })
    const { user, location } = renderApp('/')
    await user.type(screen.getByRole('textbox', { name: 'What do you want to learn?' }), 'Watercolour')
    await user.click(screen.getByText('Add details'))
    await user.type(screen.getByLabelText('Goal'), 'A landscape')
    await user.click(screen.getByRole('button', { name: 'Build my pathway' }))
    await screen.findByText('No cards yet')

    await emit(source, ['failed', { error: 'The outline could not be written. Try again.' }])
    expect(await screen.findByRole('alert')).toHaveTextContent('The outline could not be written. Try again.')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(location.pathname).toBe('/')
    expect(screen.getByRole('textbox', { name: 'What do you want to learn?' })).toHaveValue('Watercolour')
    expect(screen.getByLabelText('Goal')).toHaveValue('A landscape')
  })

  it("keeps the skill's name when the page was opened from a link", async () => {
    fakeApi({ 'GET /api/pathways/abc': pathway({ status: 'failed', error: 'It broke.' }) })
    const { user } = renderApp('/p/abc')
    await user.click(await screen.findByRole('button', { name: 'Try again' }))
    expect(screen.getByRole('textbox', { name: 'What do you want to learn?' })).toHaveValue('Watercolour')
  })

  it("says when the pathway can't be found", async () => {
    fakeApi({ 'GET /api/pathways/abc': json({ detail: 'Pathway not found' }, 404) })
    renderApp('/p/abc')
    expect(await screen.findByRole('heading', { name: "We can't find this pathway" })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Start a new one' })).toHaveAttribute('href', '/')
  })
})
