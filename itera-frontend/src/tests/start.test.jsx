import { readFileSync } from 'node:fs'
import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { read, write } from '../lib/storage'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const created = json({ id: 'abc', status: 'building' }, 201)
const pathway = json({ id: 'abc', status: 'building', skill: 'python', title: 'Python', steps: [], books: [] })

beforeEach(() => useAuthStore.setState({ user: null, token: null }))

const field = () => screen.getByRole('textbox', { name: 'What do you want to learn?' })
const build = () => screen.getByRole('button', { name: 'Build my pathway' })
const server = (routes) => fakeApi({ 'GET /api/pathways/abc': pathway, ...routes })

describe('start', () => {
  it('posts only what was filled in, remembers the pathway and opens it', async () => {
    const api = server({ 'POST /api/pathways/': created })
    const { user, location } = renderApp('/')
    await user.click(screen.getByRole('button', { name: 'Python' }))
    expect(field()).toHaveValue('Python')
    await user.click(build())
    await waitFor(() => expect(location.pathname).toBe('/p/abc'))
    expect(api.of('POST', '/api/pathways/')[0].body).toEqual({ text: 'Python' })
    expect(read('itera-pathways', [])).toEqual([{ id: 'abc', title: 'Python', created_at: expect.any(String) }])
  })

  it('posts the details when they are given, and keeps only the newest 50 ids', async () => {
    write('itera-pathways', Array.from({ length: 50 }, (_, n) => ({ id: `old${n}`, title: 't' })))
    const api = server({ 'POST /api/pathways/': created })
    const { user, location } = renderApp('/')
    await user.type(field(), '  Bookkeeping ')
    await user.click(screen.getByText('Add details'))
    await user.type(screen.getByLabelText('What you already know'), 'Spreadsheets')
    await user.type(screen.getByLabelText('Hours a week'), '5')
    await user.type(screen.getByLabelText('Weeks'), '26')
    await user.type(screen.getByLabelText('Goal'), 'A first job')
    await user.click(build())
    await waitFor(() => expect(location.pathname).toBe('/p/abc'))
    expect(api.of('POST', '/api/pathways/')[0].body).toEqual({
      text: 'Bookkeeping', background: 'Spreadsheets', hours_per_week: 5, weeks: 26, goal: 'A first job',
    })
    const stored = read('itera-pathways', [])
    expect(stored).toHaveLength(50)
    expect(stored[0].id).toBe('abc')
  })

  it("doesn't keep the id on the device when signed in", async () => {
    useAuthStore.setState({ token: 't', user: { username: 'amina' } })
    server({ 'POST /api/pathways/': created, 'GET /api/pathways/': json([]) })
    const { user, location } = renderApp('/')
    await user.type(field(), 'Python')
    await user.click(build())
    await waitFor(() => expect(location.pathname).toBe('/p/abc'))
    expect(read('itera-pathways', [])).toEqual([])
  })

  it("shows the API's message and keeps everything typed when there is no model", async () => {
    const message = 'AI pathways need GROQ_API_KEY or a local Ollama.'
    server({ 'POST /api/pathways/': json({ detail: message }, 503) })
    const { user, location } = renderApp('/')
    await user.type(field(), 'Knitting')
    await user.click(screen.getByText('Add details'))
    await user.type(screen.getByLabelText('Goal'), 'A jumper')
    await user.click(build())
    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(field()).toHaveValue('Knitting')
    expect(screen.getByLabelText('Goal')).toHaveValue('A jumper')
    expect(location.pathname).toBe('/')
    expect(build()).toBeEnabled()
  })

  it('stops one character before asking', async () => {
    const api = server({})
    const { user } = renderApp('/')
    await user.type(field(), ' C ')
    await user.click(build())
    expect(field()).toHaveAccessibleDescription('Type at least 2 characters.')
    expect(field()).toHaveFocus()
    expect(api.calls).toHaveLength(0)
  })

  it('offers to carry on with the latest pathway on this device', () => {
    write('itera-pathways', [{ id: 'new', title: 'Watercolour painting' }, { id: 'old', title: 'Python' }])
    server({})
    renderApp('/')
    expect(screen.getByRole('link', { name: 'Watercolour painting' })).toHaveAttribute('href', '/p/new')
    expect(screen.queryByRole('link', { name: 'Python' })).not.toBeInTheDocument()
  })

  it('offers to carry on with the latest pathway of the account', async () => {
    useAuthStore.setState({ token: 't', user: { username: 'amina' } })
    server({
      'GET /api/pathways/': json([
        { id: 'bad', title: 'Broken', status: 'failed' },
        { id: 'mine', title: 'Music theory', status: 'ready' },
      ]),
    })
    renderApp('/')
    expect(await screen.findByRole('link', { name: 'Music theory' })).toHaveAttribute('href', '/p/mine')
  })
})

describe('a failed pathway on this device', () => {
  const failed = json({ id: 'bad', status: 'failed', title: 'Broken', skill: 'x', error: 'No.', steps: [], books: [] })

  it('is skipped by "Carry on" and dropped from the list', async () => {
    write('itera-pathways', [{ id: 'bad', title: 'Broken' }, { id: 'good', title: 'Python' }])
    fakeApi({ 'GET /api/pathways/bad': failed, 'GET /api/pathways/good': pathway })
    renderApp('/')
    expect(await screen.findByRole('link', { name: 'Python' })).toHaveAttribute('href', '/p/good')
    expect(screen.queryByRole('link', { name: 'Broken' })).not.toBeInTheDocument()
    expect(read('itera-pathways', []).map((p) => p.id)).toEqual(['good'])
  })

  it('is dropped as soon as its page shows that it failed', async () => {
    write('itera-pathways', [{ id: 'bad', title: 'Broken' }])
    fakeApi({ 'GET /api/pathways/bad': failed })
    renderApp('/p/bad')
    expect(await screen.findByRole('alert')).toHaveTextContent('No.')
    expect(read('itera-pathways', [])).toEqual([])
  })
})

describe('the details', () => {
  it.each([
    ['What you already know', "For example: I use Excel, but I've never written code."],
    ['Goal', 'For example: get a junior data analyst job.'],
  ])('gives an example under %s', (field, example) => {
    server({})
    renderApp('/')
    expect(screen.getByRole('textbox', { name: field })).toHaveAccessibleDescription(example)
  })
})

describe('a first visit', () => {
  const PITCH = 'Get an ordered plan built around free courses, with practice, and real books where they help. No account needed.'
  const sample = () => screen.queryByRole('figure', { name: 'A card from the Python pathway' })

  it('says what Itera gives and shows one card that cannot be used', () => {
    server({})
    renderApp('/')
    expect(screen.getByText(PITCH)).toBeInTheDocument()
    const card = sample()
    expect(card).toHaveTextContent('Conditionals')
    expect(card).toHaveTextContent('step 2 · about 8 h')
    expect(card).toHaveTextContent('Problem Set 1')
    expect(card.querySelectorAll('a, button, input, [tabindex]')).toHaveLength(0)
  })

  it('has single-height rows on touch, since nothing in it is pressed', () => {
    fakeApi()
    renderApp('/')
    expect(sample().innerHTML).not.toContain('pointer-coarse')
  })

  it('shows the real CS50P entry', () => {
    server({})
    renderApp('/')
    const catalogue = readFileSync('../itera-backend/data/catalogue/courses.yaml', 'utf8').replaceAll('\r\n', '\n')
    const cs50p = catalogue.slice(catalogue.indexOf('- id: cs50p'), catalogue.indexOf('- id: cs50w'))
    const unit = cs50p.split('\n  - title: ')[2]
    expect(unit).toMatch(/^Conditionals\n/)
    expect(unit).toContain('hours: 8\n')
    expect(unit).toContain('name: Problem Set 1\n')
    expect(unit).toContain("key_points: ['Branch with if, elif and else'")
    expect(cs50p).toContain('institution: Harvard University')
    expect(sample()).toHaveTextContent('Branch with if, elif and else')
    expect(sample()).toHaveTextContent('Conditionals · Harvard University')
  })

  it('has neither once something is saved here, or when signed in', () => {
    write('itera-pathways', [{ id: 'abc', title: 'Python' }])
    server({ 'GET /api/pathways/': json([]) })
    const view = renderApp('/')
    expect(screen.queryByText(PITCH)).not.toBeInTheDocument()
    expect(sample()).not.toBeInTheDocument()
    view.unmount()
    localStorage.clear()
    useAuthStore.setState({ token: 't', user: { username: 'amina' } })
    renderApp('/')
    expect(screen.queryByText(PITCH)).not.toBeInTheDocument()
    expect(sample()).not.toBeInTheDocument()
  })

  it('has both again when the only saved pathway failed', async () => {
    write('itera-pathways', [{ id: 'bad', title: 'Broken' }])
    fakeApi({ 'GET /api/pathways/bad': json({ id: 'bad', status: 'failed', steps: [], books: [] }) })
    renderApp('/')
    expect(await screen.findByText(PITCH)).toBeInTheDocument()
  })
})
