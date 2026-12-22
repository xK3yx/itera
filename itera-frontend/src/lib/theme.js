// The theme follows the device until the learner picks one. index.html repeats the first
// lines of this before first paint.
import { read, write } from './storage'

const KEY = 'itera-theme'
const RAIL = { light: '#1d3a8a', dark: '#1b2f6b' } // the browser chrome can't read CSS variables
const media = () => window.matchMedia('(prefers-color-scheme: dark)')

let chosen = null // kept here too, so a choice holds for the visit when storage is blocked

export const getTheme = () => chosen ?? read(KEY, 'device')

function apply() {
  const choice = getTheme()
  const theme = choice === 'light' || choice === 'dark' ? choice : media().matches ? 'dark' : 'light'
  const root = document.documentElement
  root.dataset.theme = theme
  root.style.colorScheme = theme
  const meta = document.querySelector('meta[name=theme-color]')
  if (meta) meta.content = RAIL[theme]
}

export function setTheme(choice) {
  chosen = choice
  write(KEY, choice)
  apply()
}

export function initTheme() {
  apply()
  media().addEventListener('change', apply)
}
