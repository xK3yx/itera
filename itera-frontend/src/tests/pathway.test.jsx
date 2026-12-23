import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { read, write } from '../lib/storage'
import useAuthStore from '../store/authStore'
import { device } from './device'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const step = (position, fields) => ({
  id: `s${position}`, position, title: `Topic ${position}`, goal: `Goal ${position}`, hours: 8,
  key_points: [`Point ${position}a`, `Point ${position}b`], resources: [], problem_sets: [], book: null, ...fields,
})

const link = (kind, title, extra) => ({ kind, title, url: `https://example.org/${title.replaceAll(' ', '-')}`, source: 'x', ...extra })

const conditionals = step(2, {
  title: 'Conditionals',
  goal: 'Branch with if, elif and else',
  resources: [
    link('lecture', 'Week 1 lecture', { source: 'Harvard University', note: 'Unit page unavailable' }),
    link('video', 'If statements'),
    link('reading', 'Branching'),
    link('podcast', 'Unknown kind'),
    link('practice', 'Exercism Python track'),
  ],
  problem_sets: [
    { name: 'Deep Thought', url: 'https://example.org/deep' },
    { name: 'Home Federal Savings Bank', url: 'https://example.org/bank' },
  ],
  book: { title: 'Automate the Boring Stuff', authors: ['Al Sweigart'], url: 'https://openlibrary.org/works/OL1W', chapter_note: 'ch. 2' },
})

const progressOf = (steps, fields = {}, review = true) => ({
  review_enabled: review,
  steps: Object.fromEntries(
    steps.map((s, n) => [
      s.id,
      { state: n === 0 ? 'current' : 'not_started', entries: 0, last_mark: null, box: null, due_at: null, learned_at: null, checks: [], ...fields[s.id] },
    ]),
  ),
})

const pathway = (fields = {}) => ({
  id: 'abc', skill: 'python', title: "CS50's Introduction to Programming with Python", kind: 'anchored', status: 'ready',
  error: null, before_you_start: [], next_course: null, budget_note: null, formal_route: null,
  formal_route_collapsed: false, review_enabled: true, books: [], books_pending: false, owned_by_me: false,
  progress: null, steps: [step(1), conditionals, step(3)], ...fields,
})

const owned = (fields = {}, states = {}) => {
  const base = pathway(fields)
  return { ...base, owned_by_me: true, progress: progressOf(base.steps, states, base.review_enabled) }
}

const boxes = (cards = [0, 0, 0, 0], due = [0, 0, 0, 0]) => cards.map((n, i) => ({ box: i + 1, cards: n, due: due[i] }))
const review = (fields = {}) => ({ due: [], next_due_at: null, total_due: 0, learned: 0, boxes: boxes(), ...fields })

function serve(data, routes = {}) {
  return fakeApi({
    'GET /api/pathways/abc': () => json(typeof data === 'function' ? data() : data),
    'GET /api/progress/review/due': json(review()),
    ...routes,
  })
}

const signIn = () => useAuthStore.setState({ token: 't', user: { username: 'amina' } })
beforeEach(() => useAuthStore.setState({ user: null, token: null }))

const card = () => screen.findByRole('article')
const title = async () => within(await card()).getByRole('heading', { level: 2 }).textContent
const steps = () => screen.getByRole('navigation', { name: 'Steps' })

describe('the step card', () => {
  it('shows the goal, hours, grouped links, notes, problem sets and the book', async () => {
    serve(pathway())
    renderApp('/p/abc/step/2')
    const shown = await card()
    expect(within(shown).getByRole('heading', { level: 2 })).toHaveTextContent('Conditionals')
    expect(shown).toHaveTextContent('step 2 · about 8 h')
    expect(shown).toHaveTextContent('Branch with if, elif and else')
    const group = (name) => within(shown).getByRole('list', { name }).textContent
    expect(group('Watch')).toContain('Week 1 lecture')
    expect(group('Watch')).toContain('Unit page unavailable')
    expect(group('Watch')).toContain('Harvard University')
    expect(group('Watch')).toContain('If statements')
    expect(group('Read')).toContain('Branching')
    expect(group('Read')).toContain('Unknown kind')
    expect(group('Extra practice')).toContain('Exercism Python track')
    expect(within(shown).getByRole('group', { name: 'Problem sets' })).toHaveTextContent('Deep Thought')
    expect(shown).toHaveTextContent('Automate the Boring Stuff')
    expect(shown).toHaveTextContent('ch. 2')
    const out = within(shown).getByRole('link', { name: /Week 1 lecture/ })
    expect(out).toHaveAttribute('target', '_blank')
    expect(out).toHaveAccessibleName(/^Week 1 lecture ?\(opens in a new tab\)$/)
  })

  it('shows its key points when a step has no checked resource', async () => {
    serve(pathway())
    renderApp('/p/abc/step/3')
    const shown = await card()
    expect(shown).toHaveTextContent("We couldn't find a checked resource for this step.")
    expect(within(shown).getByRole('list', { name: 'Key points' })).toHaveTextContent('Point 3a')
  })

  it('has the recall action, which goes through sign-in first, and Next card', async () => {
    serve(pathway())
    renderApp('/p/abc/step/2')
    await card()
    expect(screen.getByRole('link', { name: 'Recall this card' })).toHaveAttribute('href', '/signin?next=%2Fp%2Fabc%2Fstep%2F2%2Frecall')
    expect(screen.getByRole('link', { name: 'Next card' })).toHaveAttribute('href', '/p/abc/step/3')
  })

  it('goes straight to recall for the owner, and the last step says where to go next', async () => {
    signIn()
    serve(owned({ next_course: { course_id: 'cs50w', title: 'Web Programming', url: 'https://example.org/web' } }))
    renderApp('/p/abc/step/3')
    await card()
    expect(screen.getByRole('link', { name: 'Recall this card' })).toHaveAttribute('href', '/p/abc/step/3/recall')
    expect(screen.queryByRole('link', { name: 'Next card' })).not.toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Where to go next' })).toHaveTextContent('Web Programming')
  })
})

describe('where /p/:pid goes', () => {
  it('opens the current step for the owner', async () => {
    signIn()
    serve(owned({}, { s1: { state: 'recalled' }, s2: { state: 'current' } }))
    const { location } = renderApp('/p/abc')
    await waitFor(() => expect(location.pathname).toBe('/p/abc/step/2'))
  })

  it('opens step 1 otherwise, also for a step that does not exist', async () => {
    serve(pathway())
    const { location } = renderApp('/p/abc/step/99')
    await waitFor(() => expect(location.pathname).toBe('/p/abc/step/1'))
  })
})

describe('the header', () => {
  it('names the course, the count and the budget, with Print', async () => {
    signIn()
    serve(owned({ budget_note: 'This plan needs about 12 weeks at your pace.' }, { s1: { state: 'learned' }, s2: { state: 'recalled' } }))
    renderApp('/p/abc/step/1')
    await card()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent("CS50's Introduction")
    expect(screen.getByText('Learn Python · free course from Harvard University')).toBeInTheDocument()
    expect(screen.getByText('2 of 3 recalled')).toBeInTheDocument()
    expect(screen.getByText(/about 12 weeks/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Print' })).toHaveAttribute('href', '/p/abc/print')
    expect(screen.queryByRole('button', { name: 'Track this pathway' })).not.toBeInTheDocument()
  })

  it('names no source for a course whose lectures have none', async () => {
    serve(pathway({ steps: [step(1)] }))
    renderApp('/p/abc/step/1')
    await card()
    expect(screen.getByText('Learn Python · free course')).toBeInTheDocument()
  })

  it('puts Print below the card buttons on a phone', async () => {
    device.setWidth(360)
    serve(pathway())
    renderApp('/p/abc/step/1')
    await card()
    const print = screen.getByRole('link', { name: 'Print' })
    const after = screen.getByRole('link', { name: 'Recall this card' }).compareDocumentPosition(print)
    expect(after & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('says "made for you" for a generated one and lists what to do before', async () => {
    serve(pathway({ kind: 'generated', title: 'Watercolour', skill: 'watercolour', before_you_start: [{ course_id: 'a', title: 'Drawing', url: 'https://example.org/draw' }] }))
    renderApp('/p/abc/step/1')
    await card()
    expect(screen.getByText('Learn Watercolour · made for you')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Before you start' })).toHaveTextContent('Drawing')
  })

  it.each([
    ['anchored', 'Free course from x'],
    ['generated', 'Made for you'],
  ])('does not put "Learn" before a request that starts with it (%s)', async (kind, line) => {
    const steps = [step(1, { resources: [link('lecture', 'Unit 1')] })]
    serve(pathway({ kind, skill: 'learning chinese', title: 'Chinese', steps }))
    renderApp('/p/abc/step/1')
    await card()
    expect(screen.getByText(line)).toBeInTheDocument()
    expect(screen.queryByText(/Learn learning/i)).not.toBeInTheDocument()
  })

  it('heads the page when the pathway could not be opened', async () => {
    fakeApi({ 'GET /api/pathways/abc': json({ detail: 'Itera had a problem.' }, 500) })
    renderApp('/p/abc')
    expect(await screen.findByRole('heading', { level: 1, name: "We couldn't open this pathway" }, { timeout: 5000 })).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Itera had a problem.')
  })

  it('lets a signed-in non-owner track it, showing no progress', async () => {
    signIn()
    serve(pathway(), { 'POST /api/pathways/abc/track': json({ id: 'mine' }, 201), 'GET /api/pathways/mine': json(owned({ id: 'mine' })) })
    const { user, location } = renderApp('/p/abc/step/1')
    await card()
    expect(screen.queryByText(/recalled/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Track this pathway' }))
    await waitFor(() => expect(location.pathname).toMatch(/^\/p\/mine/))
  })

  it("says when it can't find the pathway", async () => {
    fakeApi({ 'GET /api/pathways/abc': json({ detail: 'Pathway not found' }, 404) })
    renderApp('/p/abc')
    expect(await screen.findByRole('heading', { name: "We can't find this pathway" })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Start a new one' })).toHaveAttribute('href', '/')
  })
})

describe('a problem-set row', () => {
  // jsdom lays nothing out, so this holds the classes that put text on the 34px rules.
  it('keeps its words on one ruled row, in a box two rows tall under a finger', async () => {
    serve(pathway())
    renderApp('/p/abc/step/2')
    const group = within(await card()).getByRole('group', { name: 'Problem sets' })
    expect(group.innerHTML).not.toContain('leading-[68px]')
    for (const row of within(group).getAllByRole('listitem')) {
      expect(row).toHaveClass('items-start', 'pointer-coarse:min-h-[68px]')
      expect(within(row).getByRole('checkbox').parentElement).toHaveClass('items-start', 'pointer-coarse:h-[68px]')
    }
  })
})

describe('problem-set ticks', () => {
  const box = (name) => screen.getByRole('checkbox', { name })

  it('saves them for the owner', async () => {
    signIn()
    const api = serve(owned({}, { s2: { checks: [1] } }), { 'PUT /api/progress/pathways/abc/steps/s2/checks': json({ done: [0, 1] }) })
    const { user } = renderApp('/p/abc/step/2')
    await card()
    expect(box('Home Federal Savings Bank')).toBeChecked()
    await user.click(box('Deep Thought'))
    expect(box('Deep Thought')).toBeChecked()
    await waitFor(() => expect(api.of('PUT', '/api/progress/pathways/abc/steps/s2/checks')[0].body).toEqual({ done: [0, 1] }))
  })

  it('takes the tick back and says so when saving fails', async () => {
    signIn()
    serve(owned(), { 'PUT /api/progress/pathways/abc/steps/s2/checks': json({ detail: 'Database is down.' }, 500) })
    const { user } = renderApp('/p/abc/step/2')
    await card()
    await user.click(box('Deep Thought'))
    expect(await screen.findByRole('alert')).toHaveTextContent("Your tick wasn't saved")
    expect(box('Deep Thought')).not.toBeChecked()
  })

  it('keeps them on this device signed out', async () => {
    const api = serve(pathway())
    const { user } = renderApp('/p/abc/step/2')
    await card()
    await user.click(box('Deep Thought'))
    expect(read('itera-checks', {})).toEqual({ abc: { s2: [0] } })
    await user.click(screen.getByRole('link', { name: 'Next card' }))
    await user.click(within(steps()).getByRole('link', { name: /Conditionals/ }))
    expect(box('Deep Thought')).toBeChecked()
    await user.click(box('Deep Thought'))
    expect(read('itera-checks', {})).toEqual({ abc: { s2: [] } })
    expect(api.of('PUT', '/api/progress/pathways/abc/steps/s2/checks')).toHaveLength(0)
  })
})

describe('a hands-on task', () => {
  const task = 'Photograph one person by a window, then facing it, and compare the two'
  const tasked = step(1, { problem_sets: [{ name: task, task: true }] })

  it('sits under Practice with a box and no link, and is ticked like a problem set', async () => {
    serve(pathway({ steps: [tasked] }))
    const { user } = renderApp('/p/abc/step/1')
    const shown = await card()
    const practice = within(shown).getByRole('group', { name: 'Practice' })
    expect(within(practice).queryByRole('link')).not.toBeInTheDocument()
    expect(within(shown).queryByRole('group', { name: 'Problem sets' })).not.toBeInTheDocument()
    await user.click(within(practice).getByText(task))
    expect(within(practice).getByRole('checkbox', { name: task })).toBeChecked()
    expect(read('itera-checks', {})).toEqual({ abc: { s1: [0] } })
  })
})

// Review Focus 5.
describe('a long pathway', () => {
  const long = Array.from({ length: 32 }, (_, n) => step(n + 1))
  long[0].title = 'Elimination with matrices, inverses and the factorisation of a matrix into LU'
  const states = { s1: { state: 'learned', learned_at: '2020-12-25T10:00:00Z' }, s2: { state: 'recalled' }, s3: { state: 'current' } }

  it('shows five links around the step, and all of them with their state in words', async () => {
    signIn()
    serve(owned({ steps: long }, states))
    const { user } = renderApp('/p/abc/step/1')
    await card()
    const tabs = () => within(within(steps()).getByRole('list', { name: 'Nearby steps' })).getAllByRole('link')
    expect(tabs()).toHaveLength(5)
    expect(tabs()[0]).toHaveAttribute('aria-current', 'step')
    // Equal widths, and a long title gets a second line before it is cut.
    expect(tabs()[0].closest('li')).toHaveClass('flex-1', 'basis-0')
    expect(tabs()[0].querySelector('span')).toHaveClass('line-clamp-2')

    await user.click(within(steps()).getByRole('button', { name: 'All steps' }))
    const all = within(steps()).getByRole('list', { name: 'All steps' })
    const rows = within(all).getAllByRole('listitem').map((row) => row.textContent)
    expect(rows).toHaveLength(32)
    expect(rows[0]).toContain('Learned on 25 December 2020')
    expect(rows[1]).toContain('Recalled')
    expect(rows[2]).toContain('Current')
    expect(rows[3]).toContain('Not started')

    await user.click(within(all).getByRole('link', { name: /Topic 20/ }))
    await waitFor(async () => expect(await title()).toBe('Topic 20'))
    expect(tabs().map((t) => t.textContent)).toEqual(['18 Topic 18', '19 Topic 19', '20 Topic 20', '21 Topic 21', '22 Topic 22'])
    expect(within(steps()).queryByRole('list', { name: 'All steps' })).not.toBeInTheDocument()
  })

  it('opens "All steps" at the step on screen', async () => {
    const shown = []
    Element.prototype.scrollIntoView = function () {
      shown.push(this.textContent)
    }
    serve(pathway({ steps: long }))
    const { user } = renderApp('/p/abc/step/30')
    await card()
    await user.click(within(steps()).getByRole('button', { name: 'All steps' }))
    expect(shown).toEqual([expect.stringContaining('Topic 30')])
    delete Element.prototype.scrollIntoView
  })

  it('has Previous and Next instead of tabs on a phone', async () => {
    device.setWidth(360)
    serve(pathway({ steps: long }))
    renderApp('/p/abc/step/3')
    await card()
    expect(within(steps()).getByText('Step 3 of 32')).toBeInTheDocument()
    expect(within(steps()).getByRole('link', { name: 'Previous' })).toHaveAttribute('href', '/p/abc/step/2')
    expect(within(steps()).getByRole('link', { name: 'Next' })).toHaveAttribute('href', '/p/abc/step/4')
    expect(within(steps()).queryByRole('list', { name: 'Nearby steps' })).not.toBeInTheDocument()
    expect(within(steps()).getByRole('button', { name: 'All steps' })).toBeInTheDocument()
  })
})

describe('videos still to come', () => {
  const line = () => screen.queryByText("Some videos are still missing. Itera adds them when YouTube's daily limit resets.")

  it('says so under the steps while the pathway waits', async () => {
    serve(pathway({ videos_waiting: true }))
    renderApp('/p/abc/step/1')
    const shown = await card()
    expect(shown.compareDocumentPosition(line()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('says nothing otherwise', async () => {
    serve(pathway({ videos_waiting: false }))
    renderApp('/p/abc/step/1')
    await card()
    expect(line()).not.toBeInTheDocument()
  })
})

describe('the formal route', () => {
  const route = {
    id: 'nursing', gated: true, summary: 'Working as a nurse needs a licence.',
    ladder: [{ step: "Bachelor's degree", detail: 'About 4 years.' }, { step: 'Licensing exam' }],
    naming_notes: ['Titles differ.'], licence_note: 'Check the rules where you work.',
    sources: [{ title: 'O*NET OnLine: Nurses', url: 'https://example.org/onet' }],
  }
  const toggle = () => screen.getByRole('button', { name: 'Formal route' })

  it('is open for a gated skill, before the steps, and stays closed once closed', async () => {
    serve(pathway({ formal_route: route }))
    const { user, unmount } = renderApp('/p/abc/step/1')
    await card()
    expect(toggle()).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText("Bachelor's degree")).not.toHaveClass('font-mono')
    const panel = screen.getByRole('region', { name: 'Formal route' })
    expect(panel).toHaveTextContent("Bachelor's degree")
    expect(panel).toHaveTextContent('Check the rules where you work.')
    expect(panel).toHaveTextContent('Routes and names differ by country.')
    expect(panel.compareDocumentPosition(steps()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    await user.click(toggle())
    expect(panel).not.toHaveTextContent("Bachelor's degree")
    expect(read('itera-route-closed', [])).toEqual(['abc'])
    unmount()
    renderApp('/p/abc/step/1')
    await card()
    expect(toggle()).toHaveAttribute('aria-expanded', 'false')
  })

  it('is one closed row when it is only an option, and closed on a phone', async () => {
    serve(pathway({ formal_route: { ...route, gated: false }, formal_route_collapsed: true }))
    const view = renderApp('/p/abc/step/1')
    await card()
    expect(screen.getByRole('button', { name: 'Want this formally?' })).toHaveAttribute('aria-expanded', 'false')
    view.unmount()
    device.setWidth(360)
    serve(pathway({ formal_route: route }))
    renderApp('/p/abc/step/1')
    await card()
    expect(toggle()).toHaveAttribute('aria-expanded', 'false')
  })
})

describe('the whole course on video', () => {
  const video_course = { title: 'Computational Neuroscience, all lectures', url: 'https://www.youtube.com/playlist?list=PL9', channel: 'Brain Lab' }

  it('is shown once, with its title and channel, beside the books', async () => {
    serve(pathway({ video_course }))
    renderApp('/p/abc/step/1')
    await card()
    const region = screen.getByRole('region', { name: 'Whole course on video' })
    expect(within(region).getByRole('link', { name: /Computational Neuroscience, all lectures/ })).toHaveAttribute('href', video_course.url)
    expect(region).toHaveTextContent('Brain Lab')
  })

  it('is left out when there is none', async () => {
    serve(pathway({ video_course: null }))
    renderApp('/p/abc/step/1')
    await card()
    expect(screen.queryByRole('region', { name: 'Whole course on video' })).not.toBeInTheDocument()
  })
})

describe('books', () => {
  const books = [
    { work_key: '/works/OL1W', title: 'Automate the Boring Stuff', authors: ['Al Sweigart'], year: 2015, cover_id: 12, url: 'https://openlibrary.org/works/OL1W' },
    { work_key: '/works/OL2W', title: '学中文', authors: [], year: null, cover_id: null, url: 'https://openlibrary.org/works/OL2W' },
  ]

  it('lists them under the card, with covers that hide when missing', async () => {
    serve(pathway({ books }))
    renderApp('/p/abc/step/1')
    await card()
    const list = screen.getByRole('region', { name: 'Books' })
    expect(within(list).getByRole('link', { name: /学中文/ })).toBeInTheDocument()
    expect(list).toHaveTextContent('Al Sweigart · first published 2015')
    const covers = list.querySelectorAll('img')
    expect(covers).toHaveLength(1)
    expect(covers[0]).toHaveAttribute('src', 'https://covers.openlibrary.org/b/id/12-M.jpg?default=false')
    expect(covers[0]).toHaveAttribute('alt', '')
  })
})

describe('a book title', () => {
  it.each([
    ['Watercolour Painting (2nd edition)', 'Watercolour Painting'],
    ['Bookkeeping for Dummies, 3rd Edition', 'Bookkeeping for Dummies'],
    ['Nursing: Second Edition', 'Nursing'],
    ['Light Science and Magic - Revised and Updated Edition', 'Light Science and Magic'],
    ['Accounting 4th ed.', 'Accounting'],
    ['The Art of Portraits [10th Anniversary Edition]', 'The Art of Portraits'],
    ['The First Edition', 'The First Edition'],
    ['Understanding Exposure (How to Shoot)', 'Understanding Exposure (How to Shoot)'],
  ])('%s is shown as %s', async (written, shown) => {
    const book = { work_key: '/works/OL9W', title: written, authors: ['A'], year: null, cover_id: null, url: 'https://openlibrary.org/works/OL9W' }
    serve(pathway({ books: [book], steps: [step(1, { book })] }))
    renderApp('/p/abc/step/1')
    const inCard = within(await card()).getByRole('link', { name: /opens in a new tab/ })
    const inList = within(screen.getByRole('region', { name: 'Books' })).getByRole('link')
    for (const link of [inCard, inList]) expect(link.textContent.replace(/\s*\(opens in a new tab\)$/, '')).toBe(shown)
  })
})

describe('the review box', () => {
  const box = () => screen.findByRole('region', { name: 'Review box' })
  const due = ['Conditionals', 'Loops', 'Exceptions'].map((name, n) => ({
    pathway_id: 'abc', pathway_title: 'CS50P', step_id: `d${n}`, step_title: name, key_points: [], box: 1, due_at: '2026-12-21T00:00:00Z',
  }))

  it('says what it does when signed out, with a sign-in link', async () => {
    serve(pathway())
    renderApp('/p/abc/step/1')
    await card()
    const panel = await box()
    expect(panel).toHaveTextContent('Cards you recall come back')
    expect(within(panel).getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/signin?next=%2Fp%2Fabc%2Fstep%2F1')
  })

  it('counts each box in words, lists the due cards and starts a review', async () => {
    signIn()
    serve(owned(), { 'GET /api/progress/review/due': json(review({ due, total_due: 3, boxes: boxes([4, 2, 1, 0], [3, 0, 0, 0]) })) })
    renderApp('/p/abc/step/1')
    const panel = await box()
    await within(panel).findByRole('link', { name: 'Start review (3 cards)' })
    const columns = within(within(panel).getByRole('list', { name: 'Boxes' })).getAllByRole('listitem').map((c) => c.textContent)
    expect(columns).toEqual(['4 cards, 3 due1 day', '2 cards3 days', '1 card1 week', '0 cards1 month'])
    expect(within(panel).getByRole('list', { name: 'Due today' })).toHaveTextContent('Loops · CS50P')
  })

  it('says when the next card is due', async () => {
    signIn()
    serve(owned(), { 'GET /api/progress/review/due': json(review({ next_due_at: '2030-12-25T10:00:00Z' })) })
    renderApp('/p/abc/step/1')
    expect(await within(await box()).findByText('Nothing due. Next card on 25 December 2030.')).toBeInTheDocument()
  })

  it('lets the owner switch spaced review off for this pathway', async () => {
    signIn()
    let data = owned()
    const api = serve(() => data, {
      'PATCH /api/progress/pathways/abc': () => {
        data = owned({ review_enabled: false })
        return json({ review_enabled: false })
      },
    })
    const { user } = renderApp('/p/abc/step/1')
    const toggle = within(await box()).getByRole('switch', { name: 'Spaced review for this pathway' })
    expect(toggle).toBeChecked()
    await user.click(toggle)
    await waitFor(() => expect(toggle).not.toBeChecked())
    expect(api.of('PATCH', '/api/progress/pathways/abc')[0].body).toEqual({ review_enabled: false })
  })

  it('is a bar above the card under 960 px that opens', async () => {
    device.setWidth(360)
    signIn()
    serve(owned(), { 'GET /api/progress/review/due': json(review({ due, total_due: 3, boxes: boxes([3, 0, 0, 0], [3, 0, 0, 0]) })) })
    const { user } = renderApp('/p/abc/step/1')
    const shown = await card()
    const bar = await screen.findByRole('button', { name: 'Review box: 3 due' })
    expect(bar.compareDocumentPosition(shown) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.queryByRole('list', { name: 'Boxes' })).not.toBeInTheDocument()
    await user.click(bar)
    expect(screen.getByRole('list', { name: 'Boxes' })).toBeInTheDocument()
  })
})

it('keeps what the device remembers when storage already has it', async () => {
  write('itera-checks', { abc: { s2: [1] } })
  serve(pathway())
  renderApp('/p/abc/step/2')
  await card()
  expect(screen.getByRole('checkbox', { name: 'Home Federal Savings Bank' })).toBeChecked()
})
