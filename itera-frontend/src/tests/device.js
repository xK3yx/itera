// A stand-in for the device's colour scheme and screen width, which jsdom doesn't have.
const listeners = new Set()
let dark = false
let width = 1280

export const device = {
  reset() {
    dark = false
    width = 1280
    listeners.clear()
  },
  setDark(value) {
    dark = value
    listeners.forEach((listener) => listener({ matches: value }))
  },
  // Set before rendering.
  setWidth(value) {
    width = value
  },
  matchMedia: (query) => ({
    media: query,
    get matches() {
      const min = query.match(/min-width: ([\d.]+)rem/)
      return min ? width >= min[1] * 16 : query.includes('dark') && dark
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
