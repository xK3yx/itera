import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { read, write } from '../lib/storage'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const session = json({ access_token: 'tok', token_type: 'bearer', user: { username: 'amina' } }, 201)
const signedUp = json({ ...(await session.clone().json()), recovery_code: 'ABCDE-FGHJK-MNPQR-STVWX' }, 201)
const stored = [
  { id: 'one', title: 'Python', created_at: '2026-12-20T10:00:00Z' },
  { id: 'two', title: 'Music theory', created_at: '2026-12-19T10:00:00Z' },
]

beforeEach(() => useAuthStore.setState({ user: null, token: null }))

async function fill(user, values) {
  for (const [label, value] of Object.entries(values)) await user.type(screen.getByLabelText(label), value)
}

async function signUp(user) {
  await fill(user, { Email: 'a@example.com', Username: 'amina', Password: 'password123' })
  await user.click(screen.getByRole('button', { name: 'Create account' }))
}

async function signIn(user) {
  await fill(user, { Email: 'a@example.com', Password: 'password123' })
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}

describe('signing up', () => {
  it('brings the stored pathways and their ticks along, then goes on', async () => {
    write('itera-pathways', stored)
    write('itera-checks', { two: { s1: [0, 2] } })
    const server = fakeApi({
      'POST /api/v1/auth/register': signedUp,
      'POST /api/pathways/claim': json({ claimed: ['one', 'two'] }),
      'POST /api/progress/pathways/two/checks/import': json({ steps: {} }),
    })
    const { user, location } = renderApp('/signup?next=%2Fp%2Ftwo')
    await signUp(user)
    await user.click(await screen.findByRole('button', { name: "I've saved it" }))

    await waitFor(() => expect(location.pathname).toBe('/p/two'))
    expect(server.of('POST', '/api/pathways/claim')[0].body).toEqual({ ids: ['one', 'two'] })
    const [imported] = server.of('POST', '/api/progress/pathways/two/checks/import')
    expect(imported.body).toEqual({ steps: { s1: [0, 2] } })
    expect(imported.headers.get('Authorization')).toBe('Bearer tok')
    expect(server.of('POST', '/api/progress/pathways/one/checks/import')).toHaveLength(0)
    expect(read('itera-pathways', [])).toEqual([])
    expect(read('itera-checks', {})).toEqual({})
    expect(useAuthStore.getState()).toMatchObject({ token: 'tok', user: { username: 'amina' } })
  })
})

describe('claiming that goes wrong', () => {
  it('still signs in and keeps the stored ids when the claim fails', async () => {
    write('itera-pathways', stored)
    fakeApi({ 'POST /api/v1/auth/login': session, 'POST /api/pathways/claim': json({ detail: 'no' }, 500) })
    const { user, location } = renderApp('/signin')
    await signIn(user)
    await waitFor(() => expect(location.pathname).toBe('/pathways'))
    expect(useAuthStore.getState().token).toBe('tok')
    expect(read('itera-pathways', [])).toEqual(stored)
  })

  it("keeps the ids the server didn't claim", async () => {
    write('itera-pathways', stored)
    fakeApi({ 'POST /api/v1/auth/login': session, 'POST /api/pathways/claim': json({ claimed: ['one'] }) })
    const { user, location } = renderApp('/signin')
    await signIn(user)
    await waitFor(() => expect(location.pathname).toBe('/pathways'))
    expect(read('itera-pathways', [])).toEqual([stored[1]])
  })

  it('keeps ticks that could not be imported, and imports them at the next sign-in', async () => {
    write('itera-pathways', [stored[1]])
    write('itera-checks', { two: { s1: [1] } })
    let attempts = 0
    const server = fakeApi({
      'POST /api/v1/auth/login': session,
      // Claimed the first time; already owned after that.
      'POST /api/pathways/claim': () => json({ claimed: attempts ? [] : ['two'] }),
      'POST /api/progress/pathways/two/checks/import': () =>
        ++attempts === 1 ? json({ detail: 'no' }, 500) : json({ steps: {} }),
    })
    const first = renderApp('/signin')
    await signIn(first.user)
    await waitFor(() => expect(first.location.pathname).toBe('/pathways'))
    expect(read('itera-checks', {})).toEqual({ two: { s1: [1] } })
    first.unmount()

    useAuthStore.getState().signOut()
    const second = renderApp('/signin')
    await signIn(second.user)
    await waitFor(() => expect(second.location.pathname).toBe('/pathways'))
    expect(server.of('POST', '/api/progress/pathways/two/checks/import')).toHaveLength(2)
    expect(read('itera-checks', {})).toEqual({})
    expect(read('itera-pathways', [])).toEqual([])
  })
})

describe('where sign-in goes next', () => {
  it.each(['https://evil.example', '//evil.example', '/\\evil.example', 'javascript:alert(1)'])(
    'ignores next=%s',
    async (next) => {
      fakeApi({ 'POST /api/v1/auth/login': session })
      const { user, location } = renderApp(`/signin?next=${encodeURIComponent(next)}`)
      await signIn(user)
      await waitFor(() => expect(location.pathname).toBe('/pathways'))
    },
  )

  it('explains itself on the way to a recall, and keeps next across the two pages', async () => {
    fakeApi()
    const { user, location } = renderApp('/signin?next=%2Fp%2Fabc%2Fstep%2F2%2Frecall')
    expect(screen.getByText('Sign in to save what you recall. Your pathway comes with you.')).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Create an account' }))
    expect(location.pathname).toBe('/signup')
    expect(screen.getByText('Create an account to save what you recall. Your pathway comes with you.')).toBeInTheDocument()
    expect(new URLSearchParams(location.search).get('next')).toBe('/p/abc/step/2/recall')
  })
})

describe('a wrong password', () => {
  it("shows the API's message in an alert tied to the form, and keeps the email", async () => {
    fakeApi({ 'POST /api/v1/auth/login': json({ detail: 'Incorrect email or password' }, 401) })
    const { user } = renderApp('/signin')
    await signIn(user)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Incorrect email or password')
    expect(screen.getByRole('form', { name: 'Sign in' })).toHaveAccessibleDescription('Incorrect email or password')
    expect(screen.getByLabelText('Email')).toHaveValue('a@example.com')
  })
})

describe('signing out', () => {
  it('forgets everything that was fetched', async () => {
    useAuthStore.setState({ token: 't', user: { username: 'amina' } })
    fakeApi({ 'GET /api/progress/review/due': json({ total_due: 2 }) })
    const { user, client } = renderApp('/journal')
    await screen.findByRole('link', { name: 'Review box, 2 due' })
    client.setQueryData(['pathway', 'abc'], { owned_by_me: true })
    await user.click(screen.getByRole('button', { name: 'amina' }))
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(client.getQueryData(['pathway', 'abc'])).toBeUndefined()
  })
})

describe('signing out with a learner\'s work on screen', () => {
  const pathway = {
    id: 'abc', skill: 'python', title: 'CS50P', kind: 'anchored', status: 'ready', before_you_start: [], books: [],
    books_pending: false, review_enabled: true, formal_route: null, next_course: null, budget_note: null,
    owned_by_me: true,
    steps: [{ id: 's1', position: 1, title: 'Loops', goal: 'Goal', hours: 4, key_points: [], resources: [], problem_sets: [], book: null }],
    progress: { review_enabled: true, steps: { s1: { state: 'recalled', entries: 1, checks: [] } } },
  }

  it.each(['/p/abc/step/1/recall', '/p/abc/step/1', '/journal'])('leaves %s for the start page', async (path) => {
    useAuthStore.setState({ token: 't', user: { username: 'amina' } })
    fakeApi({
      'GET /api/pathways/abc': json(pathway),
      'GET /api/progress/review/due': json({ due: [], next_due_at: null, total_due: 0, learned: 0, boxes: [] }),
      'GET /api/progress/journal': json({ months: [], next_before: null }),
    })
    const { user, location } = renderApp(path)
    await screen.findByRole('heading', { level: 1 })
    await user.click(screen.getByRole('button', { name: 'amina' }))
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { name: 'What do you want to learn?' })).toBeInTheDocument()
    expect(location.pathname).toBe('/')
  })
})

describe('the password rule', () => {
  it('is shown under the field when signing up, not when signing in', () => {
    fakeApi()
    const view = renderApp('/signup')
    expect(screen.getByLabelText('Password')).toHaveAccessibleDescription(
      
      'At least 8 characters, at most 72 bytes. If you forget it, the recovery code you get next lets you set a new one.')
    view.unmount()
    renderApp('/signin')
    expect(screen.getByLabelText('Password')).not.toHaveAccessibleDescription()
  })
})
