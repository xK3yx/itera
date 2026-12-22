// End-to-end tests run against the docker compose stack, which must already be up. Not part of CI.
import { defineConfig } from '@playwright/test'
import { BASE } from './e2e/stack.js'

export default defineConfig({
  testDir: 'e2e',
  testMatch: '*.spec.js',
  workers: 1,
  timeout: 180_000,
  expect: { timeout: 15_000 },
  reporter: 'list',
  // The installed Edge, so there is no browser to download.
  use: { baseURL: BASE, channel: 'msedge', contextOptions: { reducedMotion: 'reduce' }, trace: 'retain-on-failure' },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1280, height: 800 } } },
    { name: 'phone', use: { viewport: { width: 360, height: 740 }, hasTouch: true } },
  ],
})
