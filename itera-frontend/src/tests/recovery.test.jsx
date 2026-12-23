// Forgotten passwords: the recovery code after sign-up and reset, and the Account page.
import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { write } from '../lib/storage'
import useAuthStore from '../store/authStore'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const CODE = 'ABCDE-FGHJK-MNPQR-STVWX'
const USER = { id: 'u1', username: 'amina', email: 'a@example.com' }
const entered = (status = 200) =>
  json({ access_token: 'tok', token_type: 'bearer', user: USER, recovery_code: CODE }, status)

beforeEach(() => useAuthStore.setState({ user: null, token: null }))
afterEach(() => vi.restoreAllMocks())

async function fill(user, values, within_ = screen) {
  for (const [label, value] of Object.entries(values)) await user.type(within_.getByLabelText(label), value)
}

async function signUp(user) {
  await fill(user, { Email: 'a@example.com', Username: 'amina', Password: 'password123' })
  await user.click(screen.getByRole('button', { name: 'Create account' }))
}

const codeScreen = () => screen.findByRole('heading', { name: 'Save your recovery code' })
const saved = (user) => user.click(screen.getByRole('button', { name: "I've saved it" }))
const stored = () => JSON.stringify([{ ...localStorage }, { ...sessionStorage }])

describe('after signing up', () => {
  it('shows the code and what it is for before going anywhere', async () => {
    fakeApi({ 'POST /api/v1/auth/register': entered(201) })
    const { user, location } = renderApp('/signup')
    await signUp(user)

    expect(await codeScreen()).toHaveFocus()
    expect(document.body).toHaveTextContent(CODE)
    expect(screen.getByText(/only way to set a new password/)).toBeInTheDocument()
    expect(location.pathname).toBe('/signup')
    await expect.poll(() => document.title).toBe('Save your recovery code · Itera')

    await saved(user)
    await waitFor(() => expect(location.pathname).toBe('/pathways'))
    expect(document.body).not.toHaveTextContent(CODE)
  })

  it('never puts the code in browser storage', async () => {
    fakeApi({ 'POST /api/v1/auth/register': entered(201) })
    const { user, location } = renderApp('/signup')
    await signUp(user)
    await codeScreen()
    expect(stored()).toContain('tok') // the sign-in is kept
    expect(stored()).not.toContain(CODE)
    await saved(user)
    await waitFor(() => expect(location.pathname).toBe('/pathways'))
    expect(stored()).not.toContain(CODE)
  })

  it('carries on to the recall, with the pathways claimed', async () => {
    write('itera-pathways', [{ id: 'one', title: 'Python', created_at: '2026-12-20T10:00:00Z' }])
    const server = fakeApi({
      'POST /api/v1/auth/register': entered(201),
      'POST /api/pathways/claim': json({ claimed: ['one'] }),
    })
    const { user, location } = renderApp('/signup?next=%2Fp%2Fone%2Fstep%2F2%2Frecall')
    await signUp(user)
    await codeScreen()
    await saved(user)
    await waitFor(() => expect(location.pathname).toBe('/p/one/step/2/recall'))
    expect(server.of('POST', '/api/pathways/claim')[0].body).toEqual({ ids: ['one'] })
  })

  it('copies the code', async () => {
    fakeApi({ 'POST /api/v1/auth/register': entered(201) })
    const { user } = renderApp('/signup')
    await signUp(user)
    await codeScreen()
    await user.click(screen.getByRole('button', { name: 'Copy' }))
    expect(await navigator.clipboard.readText()).toBe(CODE)
    expect(screen.getByRole('status')).toHaveTextContent('Copied')
  })

  it('says so when the browser refuses to copy', async () => {
    fakeApi({ 'POST /api/v1/auth/register': entered(201) })
    const { user } = renderApp('/signup')
    await signUp(user)
    await codeScreen()
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('no'))
    await user.click(screen.getByRole('button', { name: 'Copy' }))
    expect(screen.getByRole('status')).toHaveTextContent("Couldn't copy. Select the code and copy it yourself.")
  })

  it('downloads the code as a small text file', async () => {
    fakeApi({ 'POST /api/v1/auth/register': entered(201) })
    let blob
    URL.createObjectURL = vi.fn((made) => ((blob = made), 'blob:code'))
    URL.revokeObjectURL = vi.fn()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      expect(this.download).toBe('itera-recovery-code.txt')
      expect(this.href).toBe('blob:code')
    })
    const { user } = renderApp('/signup')
    await signUp(user)
    await codeScreen()
    await user.click(screen.getByRole('button', { name: 'Download' }))
    expect(click).toHaveBeenCalled()
    expect(blob.type).toBe('text/plain')
    const text = await blob.text()
    expect(text).toContain(CODE)
    expect(text).toContain('a@example.com')
  })
})

describe('a forgotten password', () => {
  it('is linked from sign in, keeping where to go after', async () => {
    fakeApi()
    const { user, location } = renderApp('/signin?next=%2Fjournal')
    await user.click(screen.getByRole('link', { name: 'Forgot your password?' }))
    expect(location.pathname).toBe('/forgot')
    expect(new URLSearchParams(location.search).get('next')).toBe('/journal')
    expect(screen.getByRole('heading', { name: 'Reset your password' })).toBeInTheDocument()
    expect(screen.getByText(/Without your recovery code, the password can't be reset/)).toBeInTheDocument()
  })

  async function reset(user) {
    await fill(user, { Email: 'a@example.com', 'Recovery code': 'abcde fghjk', 'New password': 'password456' })
    await user.click(screen.getByRole('button', { name: 'Set new password' }))
  }

  it('is reset with the code, then the new code is shown', async () => {
    const server = fakeApi({ 'POST /api/v1/auth/reset': entered() })
    const { user, location } = renderApp('/forgot')
    await reset(user)
    await codeScreen()
    expect(screen.getByText(/old code no longer works/)).toBeInTheDocument()
    expect(document.body).toHaveTextContent(CODE)
    expect(server.of('POST', '/api/v1/auth/reset')[0].body).toEqual({
      email: 'a@example.com', code: 'abcde fghjk', password: 'password456',
    })
    expect(useAuthStore.getState().token).toBe('tok')
    expect(stored()).not.toContain(CODE)
    await saved(user)
    await waitFor(() => expect(location.pathname).toBe('/pathways'))
  })

  it("shows the API's refusal and keeps what was typed", async () => {
    fakeApi({ 'POST /api/v1/auth/reset': json({ detail: "That email and recovery code don't match." }, 401) })
    const { user } = renderApp('/forgot')
    await reset(user)
    expect(await screen.findByRole('alert')).toHaveTextContent("That email and recovery code don't match.")
    expect(screen.getByLabelText('Recovery code')).toHaveValue('abcde fghjk')
  })
})

describe('the sign-up hint', () => {
  it('says the code is the way back in', () => {
    fakeApi()
    renderApp('/signup')
    expect(screen.getByLabelText('Password')).toHaveAccessibleDescription(
      'At least 8 characters, at most 72 bytes. If you forget it, the recovery code you get next lets you set a new one.')
  })
})

describe('the Account page', () => {
  const signedIn = () => useAuthStore.setState({ user: USER, token: 't' })
  const me = (has = true) => json({ ...USER, has_recovery_code: has })
  const form = (name) => within(screen.getByRole('form', { name }))
  const NO_CODE = /You have no recovery code yet/

  it('is reached from the username', async () => {
    signedIn()
    fakeApi({ 'GET /api/v1/auth/me': me() })
    const { user, location } = renderApp('/journal')
    const name = screen.getByRole('button', { name: 'amina' })
    await user.click(name)
    await user.click(screen.getByRole('link', { name: 'Account' }))
    expect(location.pathname).toBe('/account')
    expect(await screen.findByRole('heading', { level: 1, name: 'Account' })).toBeInTheDocument()
    expect(name).toHaveAttribute('aria-expanded', 'false')
    await expect.poll(() => document.title).toBe('Account · Itera')
  })

  it('sends a signed-out visitor to sign in, and back', async () => {
    fakeApi()
    const { location } = renderApp('/account')
    await waitFor(() => expect(location.pathname).toBe('/signin'))
    expect(new URLSearchParams(location.search).get('next')).toBe('/account')
  })

  it('suggests a code to an account without one, and only then', async () => {
    signedIn()
    fakeApi({ 'GET /api/v1/auth/me': me(false) })
    const view = renderApp('/account')
    expect(await screen.findByText(NO_CODE)).toBeInTheDocument()
    view.unmount()
    const server = fakeApi({ 'GET /api/v1/auth/me': me() })
    renderApp('/account')
    await screen.findByRole('form', { name: 'Recovery code' })
    await waitFor(() => expect(server.of('GET', '/api/v1/auth/me')).toHaveLength(1))
    expect(screen.queryByText(NO_CODE)).not.toBeInTheDocument()
  })

  it('changes the password and stays signed in with the new sign-in', async () => {
    signedIn()
    const server = fakeApi({
      'GET /api/v1/auth/me': me(),
      'POST /api/v1/auth/password': json({ access_token: 'tok2', token_type: 'bearer', user: USER }),
    })
    const { user, location, client } = renderApp('/account')
    client.setQueryData(['pathway', 'abc'], { owned_by_me: true })
    const fields = form('Change password')
    await fill(user, { 'Current password': 'password123', 'New password': 'password456' }, fields)
    await user.click(fields.getByRole('button', { name: 'Change password' }))

    expect(await screen.findByText('Password changed. Any other sign-in of this account has ended.')).toBeInTheDocument()
    expect(server.of('POST', '/api/v1/auth/password')[0].body).toEqual({
      current_password: 'password123', password: 'password456',
    })
    expect(useAuthStore.getState().token).toBe('tok2')
    expect(fields.getByLabelText('Current password')).toHaveValue('')
    expect(fields.getByLabelText('New password')).toHaveValue('')
    expect(location.pathname).toBe('/account')
    expect(client.getQueryData(['pathway', 'abc'])).toBeDefined() // the same learner: nothing to forget
  })

  it('shows a wrong current password on its own form, and stays signed in', async () => {
    signedIn()
    fakeApi({
      'GET /api/v1/auth/me': me(),
      'POST /api/v1/auth/recovery-code': json({ detail: "That isn't your current password." }, 403),
    })
    const { user } = renderApp('/account')
    const fields = form('Recovery code')
    await fill(user, { 'Current password': 'wrong-password' }, fields)
    await user.click(fields.getByRole('button', { name: 'Make a new recovery code' }))
    expect(await fields.findByRole('alert')).toHaveTextContent("That isn't your current password.")
    expect(useAuthStore.getState().token).toBe('t')
  })

  it('makes a new code, shows it once and comes back', async () => {
    signedIn()
    let has = false
    const server = fakeApi({
      'GET /api/v1/auth/me': () => me(has),
      'POST /api/v1/auth/recovery-code': () => ((has = true), json({ recovery_code: CODE })),
    })
    const { user, location } = renderApp('/account')
    await screen.findByText(NO_CODE)
    const fields = form('Recovery code')
    await fill(user, { 'Current password': 'password123' }, fields)
    await user.click(fields.getByRole('button', { name: 'Make a new recovery code' }))

    await codeScreen()
    expect(document.body).toHaveTextContent(CODE)
    expect(server.of('POST', '/api/v1/auth/recovery-code')[0].body).toEqual({ current_password: 'password123' })
    expect(stored()).not.toContain(CODE)
    await saved(user)
    expect(await screen.findByRole('heading', { level: 1, name: 'Account' })).toBeInTheDocument()
    expect(location.pathname).toBe('/account')
    expect(document.body).not.toHaveTextContent(CODE)
    await waitFor(() => expect(screen.queryByText(NO_CODE)).not.toBeInTheDocument())
    expect(form('Recovery code').getByLabelText('Current password')).toHaveValue('')
  })
})

describe('a sign-in replaced in another tab', () => {
  it('is picked up, not signed out, when the old one is refused', async () => {
    useAuthStore.setState({ user: USER, token: 'old' })
    const { api } = await import('../lib/api')
    fakeApi({
      'GET /api/x': () => {
        // Another tab changed the password while this request was on its way.
        localStorage.setItem('itera-auth', JSON.stringify({ state: { user: USER, token: 'new' }, version: 0 }))
        return json({ detail: 'Could not validate credentials' }, 401)
      },
    })
    await expect(api('/api/x')).rejects.toMatchObject({ status: 401 })
    expect(useAuthStore.getState().token).toBe('new')
  })
})
