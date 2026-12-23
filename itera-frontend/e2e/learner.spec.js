// A learner's whole visit, against the running stack. Only course pathways are built, so a run needs no
// video searches. The guide is asked one real question per run (on the desktop; the phone gets a canned
// reply), so the stack needs a Groq key or a local Ollama.
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

// Every screen, in both themes: nothing serious for axe, and nothing to scroll sideways.
async function check(page, screen) {
  for (const theme of ['light', 'dark']) {
    await page.emulateMedia({ colorScheme: theme }) // the app follows the device until told otherwise
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    await page.waitForTimeout(300) // colours ease from one theme to the other
    const { violations } = await new AxeBuilder({ page }).analyze()
    const bad = violations
      .filter((v) => v.impact === 'serious' || v.impact === 'critical')
      .map((v) => `${v.id}: ${v.nodes.map((node) => node.target.join(' ')).join(', ')}`)
    expect.soft(bad, `${screen}, ${theme}: axe`).toEqual([])
    const sideways = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect.soft(sideways, `${screen}, ${theme}: sideways scroll`).toBeLessThanOrEqual(0)
  }
}

// On a phone the top bar's links are behind "Menu".
async function fromTopBar(page, role, name) {
  const menu = page.getByRole('button', { name: 'Menu', exact: true })
  if (await menu.isVisible()) await menu.click()
  await page.getByRole('banner').getByRole(role, { name }).click()
}

// Returns once the first card is up. The course line proves it was not written by AI, which would
// spend video searches.
async function build(page, skill) {
  await page.goto('/')
  await page.getByRole('textbox', { name: 'What do you want to learn?' }).fill(skill)
  await page.getByRole('button', { name: 'Build my pathway' }).click()
  await expect(page).toHaveURL(/\/p\/[^/]+\/step\/1$/, { timeout: 60_000 })
  await expect(page.getByText(/free course from/i)).toBeVisible()
  await expect(page.getByRole('article')).toBeVisible()
}

const canned = [
  'event: token\ndata: {"type": "token", "text": "Try the lesson again, then write one small function."}\n\n',
  'event: done\ndata: {"type": "done", "message_id": "m", "links": [], "books": []}\n\n',
].join('')

test('a learner starts, recalls a card, looks back and leaves', async ({ page }, { project }) => {
  const name = `e2e${Date.now().toString(36)}${project.name}`
  const answer = 'A function is a named block of code that takes arguments and can return a value.'

  await page.goto('/')
  await check(page, 'start')
  await build(page, 'Python')
  const problemSet = page.getByRole('checkbox', { name: 'Problem Set 0' })
  await problemSet.check()
  await check(page, 'pathway, signed out')

  await page.getByRole('link', { name: 'Recall this card' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await check(page, 'sign in')
  await page.getByRole('link', { name: 'Create an account' }).click()
  await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible()
  await check(page, 'sign up')
  await page.getByLabel('Email').fill(`${name}@example.com`)
  await page.getByLabel('Username').fill(name)
  await page.getByLabel('Password').fill(`${name}-Pass1!`)
  await page.getByRole('button', { name: 'Create account' }).click()

  await expect(page.getByRole('heading', { name: 'Save your recovery code' })).toBeVisible()
  await check(page, 'recovery code')
  await page.getByRole('button', { name: "I've saved it" }).click()

  // Back on the card they were on, with the tick they made before they had an account.
  await expect(page).toHaveURL(/\/step\/1\/recall$/)
  await expect(page.getByRole('button', { name: 'Flip the card' })).toBeVisible()
  await check(page, 'recall, front')
  await page.getByRole('link', { name: 'Back to the card' }).click()
  await expect(problemSet).toBeChecked()

  await page.getByRole('link', { name: 'Recall this card' }).click()
  await page.getByRole('textbox', { name: /in your own words/ }).fill(answer)
  await page.getByRole('button', { name: 'Flip the card' }).click()
  await expect(page.getByRole('heading', { name: 'Your words and the key points' })).toBeVisible()
  await check(page, 'recall, back')
  await page.getByRole('button', { name: /^Got it/ }).click()
  await expect(page.getByText('Saved to your journal')).toBeVisible()
  await check(page, 'recall, saved')

  await fromTopBar(page, 'link', 'Journal')
  await expect(page.getByRole('article')).toContainText(answer)
  await check(page, 'journal')

  await fromTopBar(page, 'link', 'Pathways')
  await check(page, 'your pathways')
  await page.getByRole('list', { name: 'Your pathways' }).getByRole('link', { name: /Python/ }).click()
  await expect(page.getByText('1 of 10 recalled')).toBeVisible()
  const bar = page.getByRole('button', { name: 'Review box' }) // closed above the card on a narrow screen
  if (await bar.isVisible()) await bar.click()
  await expect(page.getByRole('list', { name: 'Boxes' })).toContainText('1 card')
  await check(page, 'pathway, with the review box')
  await fromTopBar(page, 'link', /^Review box/)
  await expect(page.getByText(/Nothing due today/)).toBeVisible()
  await check(page, 'review')

  await page.goBack()
  await expect(page.getByRole('article')).toBeVisible()
  if (project.name !== 'desktop') {
    await page.route('**/api/guide/pathways/*', (route) =>
      route.request().method() === 'POST'
        ? route.fulfill({ contentType: 'text/event-stream', body: canned })
        : route.continue(),
    )
  }
  await fromTopBar(page, 'button', 'Ask the guide')
  const guide = page.getByRole('dialog', { name: 'Ask the guide' })
  await guide.getByRole('textbox', { name: 'Your question' }).fill('In one sentence, what should I practise first?')
  await guide.getByRole('button', { name: 'Send' }).click()
  await expect(guide.getByRole('log')).toContainText('The guide:', { timeout: 90_000 })
  await expect(guide.getByRole('log')).toHaveAttribute('aria-busy', 'false', { timeout: 90_000 })
  await expect(guide.getByRole('alert')).toHaveCount(0)
  await check(page, 'guide')
  await guide.getByRole('button', { name: 'Close' }).click()
  const menu = page.getByRole('button', { name: 'Menu', exact: true })
  if ((await menu.isVisible()) && (await menu.getAttribute('aria-expanded')) === 'true') await menu.click()

  await page.getByRole('link', { name: 'Print', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Print' })).toBeVisible()
  await check(page, 'print')
  await page.getByRole('link', { name: 'Back to the pathway' }).click()

  await fromTopBar(page, 'button', name)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('banner').getByRole('link', { name: 'Sign in' })).toBeAttached()

  await page.goto('/nowhere')
  await check(page, 'not found')
})

// Long lists and long, non-Latin-script subjects must still fit.
for (const [skill, steps] of [
  ['Linear Algebra', 32],
  ['Learning Chinese', 12],
]) {
  test(`the ${skill} pathway fits and lists all ${steps} steps`, async ({ page }) => {
    await build(page, skill)
    await check(page, skill)
    await page.getByRole('button', { name: 'All steps' }).click()
    await expect(page.getByRole('list', { name: 'All steps' }).getByRole('listitem')).toHaveCount(steps)
    await check(page, `${skill}, all steps`)
  })
}
