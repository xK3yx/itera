import { describe, expect, it } from 'vitest'
import { refusal } from '../../e2e/guard.js'

const nobody = () => []
const mine = (port) => (port === '8080' ? ['itera'] : ['itera-h2'])

describe('npm run e2e', () => {
  it('refuses without ITERA_URL, and says why', () => {
    expect(refusal({}, nobody)).toMatch(/ITERA_URL.*localhost:8080/s)
  })

  it('refuses the project "itera"', () => {
    expect(refusal({ ITERA_URL: 'http://localhost:8090', ITERA_PROJECT: 'itera' }, nobody)).toMatch(/"itera".*real account/s)
  })

  it.each(['http://localhost:8080', 'http://127.0.0.1:8080/', 'http://[::1]:8080'])('refuses %s while "itera" answers there', (url) => {
    expect(refusal({ ITERA_URL: url, ITERA_PROJECT: 'itera-h2' }, mine)).toMatch(/"itera".*real account/s)
  })

  it('runs against another project, or another computer', () => {
    expect(refusal({ ITERA_URL: 'http://localhost:8090', ITERA_PROJECT: 'itera-h2' }, mine)).toBeNull()
    expect(refusal({ ITERA_URL: 'https://itera.example:8080' }, mine)).toBeNull()
  })
})
