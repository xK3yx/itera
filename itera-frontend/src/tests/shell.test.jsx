import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import useAuthStore from '../store/authStore'
import { blockStorage } from './device'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

beforeEach(() => {
  useAuthStore.setState({ user: null, token: null })
  fakeApi()
})

describe('shell', () => {
  it('marks the current page in the top bar', () => {
    renderApp('/journal')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Journal' })).toHaveAttribute('aria-current', 'page')
    expect(within(nav).getByRole('link', { name: 'Pathways' })).not.toHaveAttribute('aria-current')
  })

  it('has a skip link that moves focus to main', async () => {
    const { user } = renderApp('/journal')
    await user.tab()
    const skip = screen.getByRole('link', { name: 'Skip to content' })
    expect(skip).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(screen.getByRole('main')).toHaveFocus()
  })

  it('offers sign in when signed out, coming back to this page', () => {
    renderApp('/journal')
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/signin?next=%2Fjournal')
  })

  it('shows how many cards are due, in words', async () => {
    useAuthStore.setState({ user: { username: 'amina' }, token: 't' })
    const server = fakeApi({ 'GET /api/progress/review/due': json({ due: [], total_due: 3, learned: 0, boxes: [] }) })
    renderApp('/journal')
    expect(await screen.findByRole('link', { name: 'Review box, 3 due' })).toBeInTheDocument()
    const by = new Date(server.calls[0].query.get('by'))
    expect([by.getHours(), by.getMinutes()]).toEqual([23, 59])
  })

  it('signs out from the account menu', async () => {
    useAuthStore.setState({ user: { username: 'amina' }, token: 't' })
    const { user } = renderApp('/journal')
    const account = screen.getByRole('button', { name: 'amina' })
    await user.click(account)
    expect(account).toHaveAttribute('aria-expanded', 'true')
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(useAuthStore.getState().token).toBeNull()
    expect(screen.getByRole('link', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('changes the theme from the menu', async () => {
    const { user } = renderApp('/journal')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Theme' }), 'dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('opens and closes the phone menu, and Escape closes it', async () => {
    const { user } = renderApp('/journal')
    const menu = screen.getByRole('button', { name: 'Menu' })
    expect(menu).toHaveAttribute('aria-expanded', 'false')
    await user.click(menu)
    expect(menu).toHaveAttribute('aria-expanded', 'true')
    await user.keyboard('{Escape}')
    expect(menu).toHaveAttribute('aria-expanded', 'false')
    expect(menu).toHaveFocus()
  })

  it('renders with storage blocked', () => {
    blockStorage(vi)
    renderApp('/journal')
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument()
  })
})
