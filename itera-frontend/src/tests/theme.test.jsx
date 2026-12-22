import { readFileSync } from 'node:fs'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { blockStorage, device } from './device'

const theme = () => document.documentElement.dataset.theme

// A fresh module, as after a reload.
async function load() {
  vi.resetModules()
  const module = await import('../lib/theme')
  module.initTheme()
  return module
}

beforeEach(() => {
  document.head.innerHTML = '<meta name="theme-color" content="">'
})

describe('theme', () => {
  it('follows the device by default, and keeps following it', async () => {
    device.setDark(true)
    const { getTheme } = await load()
    expect(getTheme()).toBe('device')
    expect(theme()).toBe('dark')
    expect(document.documentElement.style.colorScheme).toBe('dark')
    expect(document.querySelector('meta[name=theme-color]').content).toBe('#1b2f6b')
    device.setDark(false)
    expect(theme()).toBe('light')
    expect(document.querySelector('meta[name=theme-color]').content).toBe('#1d3a8a')
  })

  it('lets a choice win over the device and survive a reload', async () => {
    const first = await load()
    first.setTheme('dark')
    device.setDark(false)
    expect(theme()).toBe('dark')
    const second = await load()
    expect(second.getTheme()).toBe('dark')
    expect(theme()).toBe('dark')
  })

  it('applies the choice for the visit when storage is blocked', async () => {
    blockStorage(vi)
    const { setTheme, getTheme } = await load()
    setTheme('dark')
    expect(getTheme()).toBe('dark')
    expect(theme()).toBe('dark')
    device.setDark(false)
    expect(theme()).toBe('dark')
  })

  describe('before first paint', () => {
    const html = readFileSync('index.html', 'utf8')
    const script = new Function(html.match(/<script>([\s\S]*?)<\/script>/)[1])

    it('applies the stored choice', () => {
      localStorage.setItem('itera-theme', '"dark"')
      script()
      expect(theme()).toBe('dark')
    })

    it('follows the device without one, even with storage blocked', () => {
      device.setDark(true)
      blockStorage(vi)
      script()
      expect(theme()).toBe('dark')
    })
  })
})
