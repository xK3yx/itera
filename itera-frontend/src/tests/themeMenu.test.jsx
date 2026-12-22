import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { setTheme } from '../lib/theme'
import useAuthStore from '../store/authStore'
import { fakeApi } from './fakeApi'
import { renderApp } from './render'

beforeEach(() => {
  useAuthStore.setState({ user: null, token: null })
  setTheme('device')
  fakeApi()
})

const button = () => screen.getByRole('button', { name: 'Theme' })
const option = (name) => screen.getByRole('menuitemradio', { name })

describe('theme menu', () => {
  it('is an icon button that opens the three choices with the current one marked', async () => {
    const { user } = renderApp('/journal')
    expect(button().querySelector('svg')).toBeInTheDocument()
    expect(button()).toHaveTextContent('')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()

    await user.click(button())
    expect(button()).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getAllByRole('menuitemradio').map((item) => item.textContent)).toEqual(['Device', 'Light', 'Dark'])
    expect(option('Device')).toHaveAttribute('aria-checked', 'true')
    expect(option('Device')).toHaveFocus()
    expect(option('Dark')).toHaveAttribute('aria-checked', 'false')

    await user.click(option('Dark'))
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    await user.click(button())
    expect(option('Dark')).toHaveAttribute('aria-checked', 'true')
  })

  it('works by keyboard: arrows move, Enter picks, Escape closes and returns focus', async () => {
    const { user } = renderApp('/journal')
    button().focus()
    await user.keyboard('{Enter}')
    await user.keyboard('{ArrowDown}')
    expect(option('Light')).toHaveFocus()
    await user.keyboard('{ArrowUp}{ArrowUp}')
    expect(option('Dark')).toHaveFocus() // wraps
    await user.keyboard('{Home}{ArrowDown}{Enter}')
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(button()).toHaveFocus()

    await user.keyboard('{Enter}{Escape}')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button()).toHaveFocus()
  })

  it('closes when focus or a click goes elsewhere', async () => {
    const { user } = renderApp('/journal')
    await user.click(button())
    await user.tab()
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    await user.click(button())
    await user.click(screen.getByRole('main'))
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  it('closes only itself on Escape inside the phone menu', async () => {
    const { user } = renderApp('/journal')
    const menu = screen.getByRole('button', { name: 'Menu' })
    await user.click(menu)
    await user.click(button())
    await user.keyboard('{Escape}')
    expect(menu).toHaveAttribute('aria-expanded', 'true')
    expect(button()).toHaveFocus()
  })
})
