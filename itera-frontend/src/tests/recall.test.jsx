import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const step = (position, fields) => ({
  id: `s${position}`, position, title: `Topic ${position}`, goal: 'g', hours: 8,
  key_points: ['A for loop repeats over items', 'break leaves a loop'], resources: [], problem_sets: [], book: null, ...fields,
})

const pathway = (fields = {}) => ({
  id: 'abc', skill: 'python', title: 'CS50P', kind: 'anchored', status: 'ready', error: null, before_you_start: [],
  next_course: null, budget_note: null, formal_route: null, formal_route_collapsed: false, review_enabled: true,
  books: [], books_pending: false, owned_by_me: true,
  progress: { review_enabled: true, steps: {} },
  steps: [step(1), step(2, { title: 'Loops' })], ...fields,
})

const DUE = '2026-12-25T10:00:00+00:00'

// The day is fixed, so the date below always reads "25 December". Timers stay real.
beforeEach(() => vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-20T10:00:00+00:00') }))
afterEach(() => vi.useRealTimers())
const saved = (card = { box: 2, due_at: DUE, learned_at: null, last_mark: 'got' }) =>
  json({ entry: { id: 'e1' }, card, step_state: 'recalled' }, 201)

const RECALL = 'POST /api/progress/pathways/abc/steps/s2/recall'

function serve(routes = {}, data = pathway()) {
  return fakeApi({
    'GET /api/pathways/abc': () => json(data),
    'GET /api/progress/review/due': json({ due: [], next_due_at: null, total_due: 0, learned: 0, boxes: [] }),
    'GET /api/guide/available': json({ available: true }),
    [RECALL]: saved(),
    ...routes,
  })
}

const signIn = () => useAuthStore.setState({ token: 't', user: { username: 'amina' } })
beforeEach(signIn)

const open = () => renderApp('/p/abc/step/2/recall')
const words = () => screen.findByRole('textbox', { name: 'Explain Loops in your own words.' })
const built = () => screen.getByRole('textbox', { name: 'What did you build or solve? (optional)' })
const flip = (user) => user.click(screen.getByRole('button', { name: 'Flip the card' }))
const mark = (name) => screen.getByRole('button', { name: new RegExp(`^${name}`) })

async function flipped(text = 'You use for to go through a list') {
  const view = open()
  await view.user.type(await words(), text)
  await flip(view.user)
  return view
}

describe('the front', () => {
  it('asks for the words and keeps the key points off the page until the flip', async () => {
    serve()
    open()
    await words()
    expect(document.body).not.toHaveTextContent('A for loop repeats over items')
    expect(screen.queryByRole('button', { name: /^Got it/ })).not.toBeInTheDocument()
  })

  it('says above the card to write from memory', async () => {
    serve()
    open()
    await words()
    expect(screen.getByText('Write what you remember without looking. The key points are on the back.')).toBeInTheDocument()
  })

  it('gives ruled writing areas with a placeholder, and keeps the second question off the rules', async () => {
    serve({}, pathway({ steps: [step(2, { title: 'Loops', problem_sets: [{ name: 'Count the till', task: true }] })] }))
    open()
    for (const field of [await words(), built()]) {
      expect(field).toHaveAttribute('placeholder', 'Write here')
      expect(field).toHaveClass('lined-field')
    }
    expect(screen.getByText(/What did you build or solve/).closest('.ruled')).toBeNull()
    expect(screen.getByText('Count the till').closest('.ruled')).toBeNull()
  })

  it("won't flip with nothing written, and says why", async () => {
    serve()
    const { user } = open()
    await user.type(await words(), '   ')
    await flip(user)
    expect(screen.getByRole('alert')).toHaveTextContent('Write a few words first')
    expect(document.body).not.toHaveTextContent('break leaves a loop')
  })

  it('counts characters once the answer is long', async () => {
    serve()
    const { user } = open()
    const field = await words()
    expect(field).toHaveAttribute('maxlength', '4000')
    expect(screen.queryByText(/of 4000/)).not.toBeInTheDocument()
    await user.click(field)
    await user.paste('a'.repeat(3600))
    expect(screen.getByText('3600 of 4000 characters')).toBeInTheDocument()
    expect(built()).toHaveAttribute('maxlength', '1000')
  })

  it.each([
    [[{ name: 'Weigh a week of takings against the till', task: true }], 'Weigh a week of takings against the till'],
    [[{ name: 'camelCase', url: 'https://x/1' }, { name: 'Coke Machine', url: 'https://x/2' }], 'Problem sets: camelCase, Coke Machine'],
  ])("shows the step's task or problem sets as help for what was built", async (problem_sets, help) => {
    serve({}, pathway({ steps: [step(2, { title: 'Loops', problem_sets })] }))
    open()
    await words()
    expect(built()).toHaveAccessibleDescription(help)
  })

  it('has no help for what was built on a step with neither', async () => {
    serve()
    open()
    await words()
    expect(built()).not.toHaveAccessibleDescription()
  })
})

it('turns Grammarly off on both writing areas, so its icons never cover the card', async () => {
  serve()
  open()
  for (const box of [await words(), built()]) {
    for (const name of ['data-gramm', 'data-gramm_editor', 'data-enable-grammarly']) {
      expect(box).toHaveAttribute(name, 'false')
    }
  }
})

describe('the back', () => {
  it('puts the words beside the key points, takes focus, and can be turned back', async () => {
    serve()
    const { user } = await flipped()
    const heading = screen.getByRole('heading', { name: 'Your words and the key points' })
    expect(heading).toHaveFocus()
    expect(screen.getByRole('list', { name: 'Key points' })).toHaveTextContent('break leaves a loop')
    expect(screen.getByRole('region', { name: 'You wrote' })).toHaveTextContent('You use for to go through a list')
    expect(screen.getByRole('textbox', { name: /Explain Loops/, hidden: true }).closest('[inert]')).not.toBeNull()
    expect(heading.closest('[inert]')).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Back to my words' }))
    expect(heading.closest('[inert]')).not.toBeNull()
    expect(await words()).toHaveValue('You use for to go through a list')
  })
})

it('hides the writing instruction once the key points have been seen', async () => {
  serve()
  const { user } = open()
  const line = () => screen.getByText('Write what you remember without looking. The key points are on the back.')
  await user.type(await words(), 'loops')
  expect(line()).not.toHaveClass('invisible')
  await flip(user)
  expect(line()).toHaveClass('invisible')
  await user.click(screen.getByRole('button', { name: 'Back to my words' }))
  expect(line()).toHaveClass('invisible')
})

// jsdom lays nothing out: a heading keeps the 1.2 line height, and pushes every line below it off the rules.
it('gives every heading in a ruled body one whole row', async () => {
  serve()
  await flipped('words')
  const headings = [...document.querySelectorAll('.ruled h3')]
  expect(headings.length).toBeGreaterThan(1)
  for (const heading of headings) expect(heading).toHaveClass('leading-[34px]')
})

describe('the self-check', () => {
  it('sends the words, the build and the mark, and says where the card went', async () => {
    const api = serve()
    const { user } = open()
    await user.type(await words(), 'for and while')
    await user.type(built(), 'a times table')
    await flip(user)
    await user.click(mark('Got it'))

    expect(await screen.findByText('Saved to your journal')).toBeInTheDocument()
    expect(screen.getByText(/Moves to the 3-day box\. Back .*25 December\./)).toBeInTheDocument()
    expect(api.of('POST', '/api/progress/pathways/abc/steps/s2/recall')[0].body).toEqual(
      { text: 'for and while', built: 'a times table', mark: 'got' },
    )
    expect(localStorage.getItem('itera-draft:s2')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Back to my words' })).not.toBeInTheDocument()
  })

  it('sends one request for two quick clicks', async () => {
    const api = serve()
    const { user } = await flipped()
    await user.dblClick(mark('Got it'))
    await screen.findByText('Saved to your journal')
    expect(api.of('POST', '/api/progress/pathways/abc/steps/s2/recall')).toHaveLength(1)
  })

  it('keeps the words and the mark when saving fails, and saves one entry on Try again', async () => {
    let tries = 0
    const api = serve({ [RECALL]: () => (++tries === 1 ? json({ detail: 'The database is busy.' }, 500) : saved()) })
    const { user } = await flipped('loops repeat')
    await user.click(mark('Partly'))
    expect(await screen.findByRole('alert')).toHaveTextContent('The database is busy.')
    expect(mark('Partly')).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('region', { name: 'You wrote' })).toHaveTextContent('loops repeat')

    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Saved to your journal')).toBeInTheDocument()
    const calls = api.of('POST', '/api/progress/pathways/abc/steps/s2/recall')
    expect(calls.map((c) => c.body.mark)).toEqual(['partly', 'partly'])
  })

  it('keeps the draft when the sign-in has ended, and restores it after signing in', async () => {
    serve({ [RECALL]: json({ detail: 'Could not validate credentials' }, 401) })
    const view = open()
    await view.user.type(await words(), 'half a thought')
    await view.user.type(built(), 'a loop')
    await flip(view.user)
    await view.user.click(mark('Got it'))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Your sign-in ended. Sign in and your words will be here.')
    expect(within(alert).getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/signin?next=%2Fp%2Fabc%2Fstep%2F2%2Frecall')
    view.unmount()

    signIn()
    serve()
    open()
    expect(await words()).toHaveValue('half a thought')
    expect(built()).toHaveValue('a loop')
  })

  it.each([
    ['Got it', { box: 3, due_at: DUE, learned_at: null }, /Moves to the 1-week box\. Back/],
    ['Partly', { box: 2, due_at: DUE, learned_at: null }, /Stays in the 3-day box\. Back/],
    ['Partly', { box: 1, due_at: DUE, learned_at: null, first: true }, /Goes in the 1-day box\. Back/],
    ['Missed', { box: 1, due_at: DUE, learned_at: null, first: true }, /Goes in the 1-day box\. Back/],
    ['Got it', { box: 2, due_at: DUE, learned_at: null, first: true }, /Moves to the 3-day box\. Back/],
    ['Missed', { box: 1, due_at: DUE, learned_at: null }, /Back to the 1-day box\. Back/],
    ['Got it', { box: 4, due_at: null, learned_at: DUE }, /Learned\. It leaves the review box and stays in your journal\./],
  ])('says what %s did to the card', async (name, card, message) => {
    serve({ [RECALL]: saved(card) })
    const { user } = await flipped()
    await user.click(mark(name))
    expect(await screen.findByText(message)).toBeInTheDocument()
  })

  it('says nothing about boxes when review is off', async () => {
    serve({ [RECALL]: saved(null) })
    const { user } = await flipped()
    await user.click(mark('Got it'))
    await screen.findByText('Saved to your journal')
    expect(document.body).not.toHaveTextContent(/box\. Back|leaves the review box/)
  })

  it('goes to the next card', async () => {
    serve({ 'POST /api/progress/pathways/abc/steps/s1/recall': saved() })
    const view = renderApp('/p/abc/step/1/recall')
    await view.user.type(await screen.findByRole('textbox', { name: /Explain Topic 1/ }), 'x')
    await flip(view.user)
    await view.user.click(mark('Got it'))
    await view.user.click(await screen.findByRole('button', { name: 'Next card' }))
    await waitFor(() => expect(view.location.pathname).toBe('/p/abc/step/2'))
  })
})

describe('AI feedback', () => {
  async function savedView(routes, user_) {
    serve(routes, user_)
    const view = await flipped()
    await view.user.click(mark('Got it'))
    await screen.findByText('Saved to your journal')
    return view
  }

  it('marks each key point covered or missed in words, then the advice', async () => {
    const { user } = await savedView({
      'POST /api/progress/entries/e1/feedback': json({ feedback: { covered: [0], missed: [1], advice: 'Look at break again.' } }),
    })
    await user.click(await screen.findByRole('button', { name: 'Get feedback' }))
    const list = await screen.findByRole('list', { name: 'Feedback on each key point' })
    const [first, second] = within(list).getAllByRole('listitem')
    expect(first).toHaveTextContent('Covered: A for loop repeats over items')
    expect(second).toHaveTextContent('Missed: break leaves a loop')
    expect(screen.getByText('Look at break again.')).toBeInTheDocument()
    expect(screen.getByText("AI feedback, based only on this step's key points.")).toBeInTheDocument()
  })

  it('shows what is wrong first, in their words, with the correction', async () => {
    const wrong = [{ point: 1, quote: 'break skips one item', correction: 'break leaves the whole loop.' }]
    const { user } = await savedView({
      'POST /api/progress/entries/e1/feedback': json({ feedback: { covered: [0], missed: [1], advice: 'Look at break again.', wrong } }),
    })
    await user.click(await screen.findByRole('button', { name: 'Get feedback' }))
    const check = await screen.findByText('Check this:')
    expect(check.closest('p')).toHaveTextContent('Check this: "break skips one item". break leaves the whole loop.')
    const list = screen.getByRole('list', { name: 'Feedback on each key point' })
    expect(check.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('waits up to 90 seconds for the feedback', async () => {
    await savedView()
    let signal
    vi.stubGlobal('fetch', (url, init) => {
      signal = init.signal
      return new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))))
    })
    vi.useFakeTimers({ shouldAdvanceTime: true })
    fireEvent.click(screen.getByRole('button', { name: 'Get feedback' }))
    await act(() => vi.advanceTimersByTimeAsync(80_000))
    expect(signal.aborted).toBe(false)
    await act(() => vi.advanceTimersByTimeAsync(11_000))
    expect(signal.aborted).toBe(true)
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach Itera.")
  })

  it("shows the API's message on a 502, and the entry stays saved", async () => {
    const message = "AI feedback didn't work this time. Your self-check is saved; try again."
    const { user } = await savedView({ 'POST /api/progress/entries/e1/feedback': json({ detail: message }, 502) })
    await user.click(await screen.findByRole('button', { name: 'Get feedback' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(screen.getByText('Saved to your journal')).toBeInTheDocument()
  })

  it('is not offered without a model', async () => {
    await savedView({ 'GET /api/guide/available': json({ available: false }) })
    expect(screen.queryByRole('button', { name: 'Get feedback' })).not.toBeInTheDocument()
  })
})

describe('who can recall', () => {
  it('sends a signed-out visitor to sign in first', async () => {
    useAuthStore.setState({ token: null, user: null })
    serve()
    const { location } = open()
    await waitFor(() => expect(location.pathname).toBe('/signin'))
    expect(location.search).toBe('?next=%2Fp%2Fabc%2Fstep%2F2%2Frecall')
  })

  it("tells someone else's visitor to track the pathway", async () => {
    serve({}, pathway({ owned_by_me: false, progress: null }))
    open()
    expect(await screen.findByText(/Track this pathway to recall its cards/)).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })
})
