// A limit answers 429 with a sentence. It shows where the action was, and nothing typed is lost.
import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const limit = (detail) => json({ detail }, 429)
const PATHWAYS = "You've made 2 AI-written pathways today, the daily limit. Course pathways, recall and review still work."
const GUIDE = "You've asked the guide 20 questions today, the daily limit. Your pathway, recall and review still work."
const FEEDBACK = "You've had AI feedback 20 times today, the daily limit. Your self-check is saved, and recall and review still work."
const SIGN_IN = 'Too many failed sign-ins. Try again in 15 minutes.'
const SIGN_UP = '10 accounts have been made from your network today, the daily limit. Try again tomorrow.'

const pathway = {
  id: 'abc', skill: 'python', title: 'CS50P', kind: 'anchored', status: 'ready', error: null, before_you_start: [],
  next_course: null, budget_note: null, formal_route: null, formal_route_collapsed: false, review_enabled: true,
  books: [], books_pending: false, owned_by_me: true, progress: { review_enabled: true, steps: {} },
  steps: [{ id: 's1', position: 1, title: 'Loops', goal: 'g', hours: 3, book: null, resources: [], problem_sets: [], key_points: ['a'] }],
}

const signedIn = {
  'GET /api/pathways/abc': json(pathway),
  'GET /api/guide/available': json({ available: true }),
  'GET /api/progress/review/due': json({ due: [], next_due_at: null, total_due: 0, learned: 0, boxes: [] }),
}

beforeEach(() => useAuthStore.setState({ user: null, token: null }))
const signIn = () => useAuthStore.setState({ token: 't', user: { username: 'amina' } })

const says = async (text) => expect(await screen.findByRole('alert')).toHaveTextContent(text)

describe('at a limit', () => {
  it('the start page keeps the skill and details', async () => {
    fakeApi({ 'POST /api/pathways/': limit(PATHWAYS) })
    const { user } = renderApp('/')
    await user.type(screen.getByLabelText('What do you want to learn?'), 'Watercolour painting')
    await user.click(screen.getByText('Add details'))
    await user.type(screen.getByLabelText('Goal'), 'Paint a garden')
    await user.click(screen.getByRole('button', { name: 'Build my pathway' }))
    await says(PATHWAYS)
    expect(screen.getByLabelText('What do you want to learn?')).toHaveValue('Watercolour painting')
    expect(screen.getByLabelText('Goal')).toHaveValue('Paint a garden')
  })

  it('the guide puts the question back in its box', async () => {
    signIn()
    fakeApi({ ...signedIn, 'GET /api/guide/pathways/abc': json([]), 'POST /api/guide/pathways/abc': limit(GUIDE) })
    const { user } = renderApp('/p/abc/step/1')
    await user.click(await screen.findByRole('button', { name: 'Ask the guide' }))
    await screen.findByRole('dialog', { name: 'Ask the guide' })
    const box = screen.getByRole('textbox', { name: 'Your question' })
    await waitFor(() => expect(screen.getByRole('list', { name: 'Example questions' })).toBeInTheDocument())
    await user.type(box, 'Why is my loop endless?')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    await says(GUIDE)
    expect(box).toHaveValue('Why is my loop endless?')
  })

  it('feedback says so on the back of the card, under the words that were saved', async () => {
    signIn()
    fakeApi({
      ...signedIn,
      'POST /api/progress/pathways/abc/steps/s1/recall': json(
        { entry: { id: 'e1' }, card: null, step_state: 'recalled' }, 201),
      'POST /api/progress/entries/e1/feedback': limit(FEEDBACK),
    })
    const { user } = renderApp('/p/abc/step/1/recall')
    await user.type(await screen.findByRole('textbox', { name: 'Explain Loops in your own words.' }), 'for repeats')
    await user.click(screen.getByRole('button', { name: 'Flip the card' }))
    await user.click(screen.getByRole('button', { name: /^Got it/ }))
    await user.click(await screen.findByRole('button', { name: 'Get feedback' }))
    await says(FEEDBACK)
    expect(screen.getByRole('heading', { name: 'You wrote' }).parentElement).toHaveTextContent('for repeats')
  })

  it.each([
    ['sign in', '/signin', 'POST /api/v1/auth/login', SIGN_IN, { Email: 'a@example.com', Password: 'password123' }, 'Sign in'],
    ['sign up', '/signup', 'POST /api/v1/auth/register', SIGN_UP,
      { Email: 'a@example.com', Username: 'amina', Password: 'password123' }, 'Create account'],
  ])('%s keeps what was typed', async (_, path, route, sentence, values, button) => {
    fakeApi({ [route]: limit(sentence) })
    const { user } = renderApp(path)
    for (const [label, value] of Object.entries(values)) await user.type(screen.getByLabelText(label), value)
    await user.click(screen.getByRole('button', { name: button }))
    await says(sentence)
    for (const [label, value] of Object.entries(values)) expect(screen.getByLabelText(label)).toHaveValue(value)
  })
})
