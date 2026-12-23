import { screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const NEXT = '2026-12-25T10:00:00+00:00'

// The day is fixed, so the date below always reads "25 December". Timers stay real.
beforeEach(() => vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-20T10:00:00+00:00') }))
afterEach(() => vi.useRealTimers())
const card = (n, fields) => ({
  pathway_id: 'abc', pathway_title: 'CS50P', step_id: `s${n}`, step_title: `Topic ${n}`,
  key_points: [`Point ${n}`], problem_sets: [], box: 1, due_at: NEXT, ...fields,
})
const due = (cards, fields) => ({ due: cards, next_due_at: null, total_due: cards.length, learned: 0, boxes: [], ...fields })

// The queue is asked for with limit=20; the top bar and the finish screen ask with limit=1.
function serve(queues, after = due([], { next_due_at: NEXT }), routes = {}) {
  let round = 0
  const recall = json({ entry: { id: 'e1' }, card: { box: 2, due_at: NEXT, learned_at: null }, step_state: 'recalled' }, 201)
  return fakeApi({
    'GET /api/progress/review/due': (call) => json(call.query.get('limit') === '20' ? queues[round++] : after),
    'GET /api/guide/available': json({ available: false }),
    ...Object.fromEntries([1, 2, 3].map((n) => [`POST /api/progress/pathways/abc/steps/s${n}/recall`, recall])),
    ...routes,
  })
}

beforeEach(() => useAuthStore.setState({ token: 't', user: { username: 'amina' } }))

const question = (n) => screen.findByRole('heading', { name: `Explain Topic ${n} in your own words.` })
const button = (name) => screen.getByRole('button', { name })

async function recall(user, mark = 'Got it') {
  await user.type(screen.getByRole('textbox', { name: /^Explain/ }), 'words')
  await user.click(button('Flip the card'))
  await user.click(button(new RegExp(`^${mark}`)))
  await screen.findByText('Saved to your journal')
}

// The line above the card, whatever it is split into.
const position = (line) => screen.getByText((_, element) => element.tagName === 'P' && element.textContent === line)

describe('a review session', () => {
  it('runs the due cards in order, puts a skipped one last and never repeats a missed one', async () => {
    const api = serve([due([card(1), card(2), card(3)])])
    const { user } = renderApp('/review')
    await question(1)
    expect(position('Card 1 of 3 · Topic 1 · CS50P')).toBeInTheDocument()
    expect(screen.getByText('Write what you remember without looking. The key points are on the back.')).toBeInTheDocument()
    expect(api.of('GET', '/api/progress/review/due').some((c) => c.query.get('limit') === '20' && c.query.get('by'))).toBe(true)

    await user.click(button('Skip this card'))
    expect(await question(2)).toHaveFocus()
    expect(position('Card 1 of 3 · Topic 2 · CS50P')).toBeInTheDocument()
    await recall(user, 'Missed')
    expect(screen.queryByRole('button', { name: 'Skip this card' })).not.toBeInTheDocument()
    await user.click(button('Next card'))

    await question(3)
    expect(position('Card 2 of 3 · Topic 3 · CS50P')).toBeInTheDocument()
    await recall(user)
    await user.click(button('Next card'))

    await question(1) // the skipped one
    expect(screen.queryByRole('button', { name: 'Skip this card' })).not.toBeInTheDocument() // nothing to go behind
    await recall(user)
    await user.click(button('Finish'))

    expect(await screen.findByRole('heading', { name: 'Done for today' })).toHaveFocus()
    expect(screen.getByText('3 cards reviewed: 2 recalled, 1 missed.')).toBeInTheDocument()
    expect(await screen.findByText(/Next card due .*25 December\./)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Review the next/ })).not.toBeInTheDocument()
  })

  it('cannot skip a card while its mark is being saved', async () => {
    serve([due([card(1), card(2)])], undefined, {
      'POST /api/progress/pathways/abc/steps/s1/recall': () => new Promise(() => {}),
    })
    const { user } = renderApp('/review')
    await question(1)
    await user.type(screen.getByRole('textbox', { name: /^Explain/ }), 'words')
    await user.click(button('Flip the card'))
    await user.click(button(/^Got it/))
    expect(screen.queryByRole('button', { name: 'Skip this card' })).not.toBeInTheDocument()
  })

  it.each([
    ['Partly', '1 card reviewed: 1 recalled.'],
    ['Missed', '1 card reviewed: 1 missed.'],
  ])('leaves out a part that is zero (%s)', async (mark, line) => {
    serve([due([card(1)])])
    const { user } = renderApp('/review')
    await question(1)
    await recall(user, mark)
    await user.click(button('Finish'))
    expect(await screen.findByText(line)).toBeInTheDocument()
  })

  it("shows the card's task or problem sets under what was built", async () => {
    serve([due([card(1, { problem_sets: [{ name: 'Coke Machine', url: 'https://x/1' }] })])])
    renderApp('/review')
    await question(1)
    expect(screen.getByRole('textbox', { name: /What did you build/ })).toHaveAccessibleDescription('Problem sets: Coke Machine')
  })

  it('offers the rest when more were due than one session takes', async () => {
    serve([due([card(1)], { total_due: 21 }), due([card(2)])], due([card(2)], { total_due: 20 }))
    const { user } = renderApp('/review')
    await question(1)
    await recall(user)
    await user.click(button('Finish'))
    await user.click(await screen.findByRole('button', { name: 'Review the next 20' }))
    await question(2)
    expect(position('Card 1 of 1 · Topic 2 · CS50P')).toBeInTheDocument()
  })

  it.each([
    [NEXT, /Nothing due today\. Next card due .*25 December\./],
    [null, /Nothing due today\. A card you recall comes back here\./],
  ])('with nothing due says when the next one is (%s)', async (next_due_at, message) => {
    serve([due([], { next_due_at })])
    renderApp('/review')
    expect(await screen.findByText(message)).toBeInTheDocument()
  })

  it('asks a signed-out visitor to sign in', async () => {
    useAuthStore.setState({ token: null, user: null })
    serve([])
    const { location } = renderApp('/review')
    await waitFor(() => expect(location.pathname).toBe('/signin'))
    expect(location.search).toBe('?next=%2Freview')
  })

  it('keeps the card on screen when the sign-in ends', async () => {
    serve([due([card(1)])], due([]), {
      'POST /api/progress/pathways/abc/steps/s1/recall': json({ detail: 'no' }, 401),
    })
    const { user, location } = renderApp('/review')
    await question(1)
    await user.type(screen.getByRole('textbox', { name: /^Explain/ }), 'words')
    await user.click(button('Flip the card'))
    await user.click(button(/^Got it/))
    expect(await screen.findByRole('alert')).toHaveTextContent('Your sign-in ended.')
    expect(location.pathname).toBe('/review')
  })
})
