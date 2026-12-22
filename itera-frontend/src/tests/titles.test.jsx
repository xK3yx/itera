import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { shownTitle } from '../lib/stepTitle'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const step = (position, title) => ({
  id: `s${position}`, position, title, goal: 'Goal', hours: 8, key_points: ['A point'],
  resources: [], problem_sets: [], book: null,
})

const pathway = {
  id: 'abc', skill: 'python', title: 'CS50P', kind: 'anchored', status: 'ready', error: null, before_you_start: [],
  next_course: null, budget_note: null, formal_route: null, formal_route_collapsed: false, review_enabled: true,
  books: [], books_pending: false, owned_by_me: true,
  steps: [step(1, 'Unit 1: Functions'), step(2, 'Unit 2: Loops'), step(3, 'Unit 7: Exceptions')],
  progress: {
    review_enabled: true,
    steps: Object.fromEntries(['s1', 's2', 's3'].map((id) => [
      id, { state: 'not_started', entries: 0, last_mark: null, box: null, due_at: null, learned_at: null, checks: [] },
    ])),
  },
}

const card = {
  pathway_id: 'abc', pathway_title: 'CS50P', step_id: 's2', step_position: 2, step_title: 'Unit 2: Loops',
  key_points: [], problem_sets: [], box: 1, due_at: '2026-12-21T00:00:00Z',
}
const entry = {
  id: 'e1', created_at: '2026-12-21T10:00:00Z', pathway_id: 'abc', pathway_title: 'CS50P', step_position: 2,
  step_title: 'Unit 2: Loops', text: 'Text', built: null, mark: 'got_it', feedback: null, key_points: [],
}

const serve = () =>
  fakeApi({
    'GET /api/pathways/abc': json(pathway),
    'GET /api/pathways/': json([]),
    'GET /api/progress/review/due': json({
      due: [card], next_due_at: null, total_due: 1, learned: 0,
      boxes: [1, 2, 3, 4].map((box) => ({ box, cards: box === 1 ? 1 : 0, due: box === 1 ? 1 : 0 })),
    }),
    'GET /api/progress/journal': json({ months: [{ month: '2026-12', entries: [entry] }], next_before: null }),
  })

beforeEach(() => {
  useAuthStore.setState({ token: 't', user: { username: 'amina' } })
  document.title = 'Itera'
  serve()
})

describe('the browser tab title', () => {
  it.each([
    ['/', 'Start a pathway · Itera'],
    ['/signin', 'Sign in · Itera'],
    ['/signup', 'Create your account · Itera'],
    ['/p/abc/step/2', 'Loops · CS50P · Itera'],
    ['/p/abc/step/2/recall', 'Recall: Loops · CS50P · Itera'],
    ['/p/abc/print', 'CS50P · Itera'],
    ['/pathways', 'Your pathways · Itera'],
    ['/review', 'Review · Itera'],
    ['/journal', 'Journal · Itera'],
    ['/nowhere', 'Not here · Itera'],
  ])('at %s is "%s"', async (path, title) => {
    renderApp(path)
    await expect.poll(() => document.title).toBe(title)
  })
})

describe('a "Unit N:" prefix that repeats the step number', () => {
  it('is dropped, and nothing else is', () => {
    expect(shownTitle('Unit 2: Loops', 2)).toBe('Loops')
    expect(shownTitle('Unit 7: Exceptions', 3)).toBe('Unit 7: Exceptions')
    expect(shownTitle('Unit 2:', 2)).toBe('Unit 2:')
    expect(shownTitle('Units of measure', 2)).toBe('Units of measure')
  })

  it('is left out of the card, the tabs and "All steps"', async () => {
    const { user } = renderApp('/p/abc/step/2')
    const shown = await screen.findByRole('article')
    expect(within(shown).getByRole('heading', { level: 2 })).toHaveTextContent(/^Loops$/)
    await user.click(screen.getByRole('button', { name: 'All steps' }))
    const all = screen.getByRole('list', { name: 'All steps' })
    expect(all).toHaveTextContent('Functions')
    expect(all).not.toHaveTextContent('Unit 1:')
    expect(all).toHaveTextContent('Unit 7: Exceptions')
    expect(document.body).not.toHaveTextContent('Unit 2:')
  })

  it.each(['/p/abc/step/2/recall', '/p/abc/print', '/review', '/journal'])('is left out at %s', async (path) => {
    renderApp(path)
    await expect.poll(() => document.body.textContent).toContain('Loops')
    expect(document.body).not.toHaveTextContent('Unit 2:')
  })
})
