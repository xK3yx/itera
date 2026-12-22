// A stand-in for the device's colour-scheme setting, which jsdom doesn't have.
const listeners = new Set()
let dark = false

export const device = {
  reset() {
    dark = false
    listeners.clear()
  },
  setDark(value) {
    dark = value
    listeners.forEach((listener) => listener({ matches: value }))
  },
  matchMedia: (query) => ({
    media: query,
    get matches() {
      return query.includes('dark') && dark
    },
    addEventListener: (_, listener) => listeners.add(listener),
    removeEventListener: (_, listener) => listeners.delete(listener),
  }),
}

// localStorage in a private window or when full: every call throws.
export function blockStorage(vi) {
  for (const method of ['getItem', 'setItem', 'removeItem']) {
    vi.spyOn(Storage.prototype, method).mockImplementation(() => {
      throw new DOMException('blocked', 'SecurityError')
    })
  }
}
