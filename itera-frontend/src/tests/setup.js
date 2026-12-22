import '@testing-library/jest-dom'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'
import { device } from './device'

// A page loaded when first opened can take over the default second to appear.
configure({ asyncUtilTimeout: 5000 })

beforeEach(() => {
  device.reset()
  vi.stubGlobal('matchMedia', device.matchMedia)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  localStorage.clear()
  document.documentElement.removeAttribute('data-theme')
})
