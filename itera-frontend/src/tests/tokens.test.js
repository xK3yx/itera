import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const css = readFileSync('src/index.css', 'utf8')

function tokens(theme) {
  const block = css.match(new RegExp(`\\[data-theme=${theme}\\]\\s*\\{([^}]*)\\}`))[1]
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/g)].map((m) => [m[1], m[2]]))
}

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a, b) {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (light + 0.05) / (dark + 0.05)
}

// [foreground, backgrounds]
const TEXT = [
  ['ink', ['ground', 'surface', 'tab', 'due', 'box']],
  ['muted', ['ground', 'surface', 'tab']],
  ['link', ['ground', 'surface']],
  ['link-hover', ['ground', 'surface']],
  ['red-ink', ['ground', 'surface', 'due']],
  ['on-rail', ['rail', 'rail-hover']],
  ['on-rail-muted', ['rail']],
  ['on-fill', ['action', 'action-hover', 'recall', 'recall-hover']],
]
const EDGES = [
  ['field', ['surface', 'ground']],
  ['focus', ['surface', 'ground', 'tab']],
  ['on-rail', ['rail']], // the focus ring on the top bar
]

describe.each(['light', 'dark'])('%s tokens', (theme) => {
  const t = tokens(theme)

  it.each(TEXT.flatMap(([fg, bgs]) => bgs.map((bg) => [fg, bg])))('%s on %s reads at 4.5:1', (fg, bg) => {
    expect(contrast(t[fg], t[bg])).toBeGreaterThanOrEqual(4.5)
  })

  it.each(EDGES.flatMap(([fg, bgs]) => bgs.map((bg) => [fg, bg])))('%s on %s shows at 3:1', (fg, bg) => {
    expect(contrast(t[fg], t[bg])).toBeGreaterThanOrEqual(3)
  })
})

it('gives both themes the same tokens', () => {
  expect(Object.keys(tokens('dark')).sort()).toEqual(Object.keys(tokens('light')).sort())
})

it('keeps hex values out of components', () => {
  const sources = import.meta.glob('../{ui,features}/**/*.jsx', { query: '?raw', import: 'default', eager: true })
  for (const [file, source] of Object.entries(sources)) {
    expect(source, file).not.toMatch(/#[0-9a-fA-F]{6}\b|\bdark:/)
  }
})
