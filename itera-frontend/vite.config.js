import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { manifest: true },
  server: {
    proxy: {
      '/api': process.env.VITE_API_PROXY || 'http://localhost:8000',
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/tests/setup.js',
    testTimeout: 15_000, // whole flows, with the files running in parallel on a busy machine
    expect: { poll: { timeout: 5000 } },
    include: ['src/**/*.test.{js,jsx}'], // e2e/ belongs to Playwright
  },
})