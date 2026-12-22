// Every screen, in both themes, on a desktop and a phone: for looking at, not for asserting.
//   node e2e/shots.js <folder> <seed.json>
// The seed file (an account and its pathways) is made on the first run and reused after, so two runs
// show the same data. It holds a sign-in token: keep it out of the repo.
import { chromium } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { api, BASE, build, sql } from './stack.js'

const [out, seedFile] = process.argv.slice(2)
if (!out || !seedFile) throw new Error('usage: node e2e/shots.js <folder> <seed.json>')
mkdirSync(out, { recursive: true })

async function account(prefix) {
  const name = `${prefix}${Date.now().toString(36)}`
  const password = `${name}-Pass1!`
  const { access_token: token, user } = await api('/api/v1/auth/register', {
    body: { email: `${name}@example.com`, username: name, password },
  })
  return { token, user }
}

async function seed() {
  const main = await account('shots')
  const fresh = await account('empty')
  const python = await build('Python', main.token)
  const linear = await build('Linear Algebra', main.token)
  const chinese = await build('Learning Chinese', main.token)
  const device = await build('Python')
  const recall = (n, mark, text) =>
    api(`/api/progress/pathways/${python.id}/steps/${python.steps[n].id}/recall`, {
      token: main.token,
      body: { text, mark, built: n === 0 ? 'A tip calculator that splits a bill between friends.' : undefined },
    })
  const first = await recall(0, 'got', 'A function is a named block of code. It takes parameters and can return a value.')
  await recall(1, 'partly', 'if, elif and else pick one branch. I always forget how match works.')
  await recall(2, 'missed', 'for goes over a sequence and while repeats until its condition is false.')
  await api(`/api/progress/entries/${first.entry.id}/feedback`, { token: main.token, method: 'POST' })
  sql(`update review_cards set due_at = now() - interval '1 hour' where pathway_id = '${python.id}'`)
  return { main, fresh, python: python.id, linear: linear.id, chinese: chinese.id, device: device.id }
}

const data = existsSync(seedFile) ? JSON.parse(readFileSync(seedFile, 'utf8')) : await seed()
writeFileSync(seedFile, JSON.stringify(data))

const { main, fresh, python, linear, chinese, device } = data
const onDevice = { 'itera-pathways': [{ id: device, title: 'Python', created_at: new Date().toISOString() }] }
const json = (body, status = 200) => (route) => route.fulfill({ status, json: body })
const step = (n, title) => ({ id: `b${n}`, position: n, title, goal: 'Say what it is for and use it once', hours: 4, key_points: [], resources: [], problem_sets: [], book: null })
const building = (status, fields) =>
  json({ id: 'building', skill: 'Bookkeeping', title: '', status, error: null, steps: [], books: [], books_pending: false, before_you_start: [], ...fields })
const chat = [
  { role: 'user', content: 'Explain Loops with a simpler example' },
  {
    role: 'assistant',
    content: 'A loop repeats a block.\n\n```python\nfor i in range(3):\n    print(i)\n```\n\nThe lesson: https://cs50.harvard.edu/python/weeks/2/ and a guess: https://example.com/loops',
    links: [{ url: 'https://cs50.harvard.edu/python/weeks/2/', verified: true }, { url: 'https://example.com/loops', verified: false }],
    books: [{ title: 'Automate the Boring Stuff with Python', author: 'Al Sweigart', verified: true, url: 'https://openlibrary.org/' }],
  },
]
const noGuide = { '**/api/guide/pathways/*': json([]) }

const flip = async (page) => {
  await page.getByRole('textbox').first().fill('A loop repeats a block of code.\nfor goes over a sequence.')
  await page.getByRole('button', { name: 'Flip the card' }).click()
  await page.getByRole('heading', { name: 'Your words and the key points' }).waitFor()
}
const openGuide = async (page) => {
  const menu = page.getByRole('button', { name: 'Menu', exact: true })
  if (await menu.isVisible()) await menu.click()
  await page.getByRole('button', { name: 'Ask the guide' }).click()
  await page.getByRole('dialog').waitFor()
}

// name, path, {who, storage, routes, act, full}
const SCREENS = [
  ['start-first', '/'],
  ['start-returning', '/', { storage: onDevice }],
  ['start-signed-in', '/', { who: main }],
  ['building', '/p/building', { routes: { '**/api/pathways/building': building('building', { steps: [step(1, 'What a ledger is'), step(2, 'Debits and credits')] }), '**/api/pathways/building/stream': () => {} } }],
  ['build-failed', '/p/building', { routes: { '**/api/pathways/building': building('failed', { error: "The AI didn't answer in time. Try again in a minute." }) } }],
  ['signin', '/signin'],
  ['signin-error', '/signin', { act: async (page) => {
    await page.getByLabel('Email').fill('nobody@example.com')
    await page.getByLabel('Password').fill('wrong-password')
    await page.getByRole('button', { name: 'Sign in' }).last().click()
    await page.getByRole('alert').waitFor()
  } }],
  ['signup', `/signup?next=${encodeURIComponent(`/p/${python}/step/1/recall`)}`],
  ['pathway-signed-out', `/p/${device}/step/3`],
  ['pathway-owned', `/p/${python}/step/3`, { who: main }],
  ['pathway-linear-all-steps', `/p/${linear}/step/7`, { who: main, act: (page) => page.getByRole('button', { name: 'All steps' }).click() }],
  ['pathway-chinese', `/p/${chinese}/step/1`, { who: main }],
  ['pathway-not-found', '/p/nothinghere'],
  ['pathway-error', `/p/${python}`, { routes: { [`**/api/pathways/${python}`]: json({ detail: 'Itera had a problem. Try again in a minute.' }, 500) } }],
  ['not-found', '/nowhere'],
  ['pathways', '/pathways', { who: main }],
  ['pathways-device', '/pathways', { storage: onDevice }],
  ['pathways-empty', '/pathways', { who: fresh }],
  ['recall-front', `/p/${python}/step/4/recall`, { who: main }],
  ['recall-back', `/p/${python}/step/4/recall`, { who: main, act: flip }],
  ['recall-saved', `/p/${python}/step/4/recall`, { who: main,
    routes: { '**/steps/*/recall': json({ entry: { id: 'e', text: 'x' }, card: { box: 2, due_at: new Date(Date.now() + 3 * 864e5).toISOString(), learned_at: null }, step_state: 'recalled' }, 201) },
    act: async (page) => {
      await flip(page)
      await page.getByRole('button', { name: /^Got it/ }).click()
      await page.getByText('Saved to your journal').waitFor()
    } }],
  ['review', '/review', { who: main }],
  ['review-empty', '/review', { who: fresh }],
  ['journal', '/journal', { who: main }],
  ['journal-feedback-open', '/journal', { who: main, act: (page) => page.locator('summary').click() }],
  ['journal-empty', '/journal', { who: fresh }],
  ['journal-error', '/journal', { who: main, routes: { '**/api/progress/journal*': json({ detail: 'Itera had a problem. Try again in a minute.' }, 500) } }],
  ['guide-empty', `/p/${python}/step/3`, { who: main, routes: noGuide, act: openGuide, full: false }],
  ['guide-reply', `/p/${python}/step/3`, { who: main, routes: { '**/api/guide/pathways/*': json(chat) }, act: openGuide, full: false }],
  ['guide-error', `/p/${python}/step/3`, { who: main, full: false,
    routes: { '**/api/guide/pathways/*': (route) => (route.request().method() === 'GET' ? route.fulfill({ json: [] }) : route.fulfill({ status: 503, json: { detail: 'The guide needs a Groq key or a local Ollama.' } })) },
    act: async (page) => {
      await openGuide(page)
      await page.getByLabel('Your question').fill('What next?')
      await page.getByRole('button', { name: 'Send' }).click()
      await page.getByRole('alert').waitFor()
    } }],
  ['print', `/p/${python}/print`],
  ['phone-menu', `/p/${python}/step/3`, { who: main, phone: true, full: false, act: (page) => page.getByRole('button', { name: 'Menu', exact: true }).click() }],
]

const SIZES = [['1280', 1280, 800], ['360', 360, 740]]
const browser = await chromium.launch({ channel: 'msedge' })
const only = process.env.ONLY?.split(',')
const problems = []
for (const theme of ['light', 'dark']) {
  for (const [size, width, height] of SIZES) {
    for (const [name, path, options = {}] of SCREENS) {
      const { who, storage = {}, routes = {}, act, full = true, phone } = options
      if ((phone && size !== '360') || (only && !only.includes(name))) continue
      const context = await browser.newContext({ viewport: { width, height }, hasTouch: size === '360', reducedMotion: 'reduce' })
      const stored = { ...storage, 'itera-theme': theme, ...(who && { 'itera-auth': { state: { user: who.user, token: who.token }, version: 0 } }) }
      await context.addInitScript((items) => {
        for (const [key, value] of Object.entries(items)) localStorage.setItem(key, JSON.stringify(value))
      }, stored)
      const page = await context.newPage()
      for (const [pattern, handler] of Object.entries(routes)) await page.route(pattern, handler)
      try {
        await page.goto(BASE + path)
        await page.locator('h1, [role=alert]').first().waitFor({ timeout: 15000 })
        await page.waitForTimeout(700)
        if (act) await act(page)
        await page.waitForTimeout(500)
        const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        if (wide > 0) problems.push(`${name} ${size} ${theme}: ${wide}px sideways`)
        await page.screenshot({ path: `${out}/${name}-${size}-${theme}.png`, fullPage: full })
      } catch (error) {
        problems.push(`${name} ${size} ${theme}: ${error.message.split('\n')[0]}`)
      }
      await context.close()
    }
  }
}
await browser.close()
console.log(problems.join('\n') || 'every screen captured, no sideways scroll')
