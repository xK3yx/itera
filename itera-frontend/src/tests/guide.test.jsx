import { act, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { richText } from '../lib/richText'
import useAuthStore from '../store/authStore'
import { render } from '@testing-library/react'
import { device } from './device'
import { fakeApi, json, stream } from './fakeApi'
import { renderApp } from './render'

const step = (position, title) => ({
  id: `s${position}`, position, title, goal: 'g', hours: 3, book: null, resources: [], problem_sets: [], key_points: [],
})
const pathway = (fields) => ({
  id: 'abc', skill: 'python', title: 'CS50P', kind: 'anchored', status: 'ready', error: null, before_you_start: [],
  next_course: null, budget_note: null, formal_route: null, formal_route_collapsed: false, review_enabled: true,
  books: [], books_pending: false, owned_by_me: true, progress: { review_enabled: true, steps: {} },
  steps: [step(1, 'Functions'), step(2, 'Loops')], ...fields,
})

const GOOD = 'https://docs.example/loops'
const BAD = 'https://made.up/loops'
const DROPPED = "The connection dropped, so this reply wasn't saved. Ask again."

let reply
function serve(routes = {}, data = pathway()) {
  reply = stream()
  return fakeApi({
    'GET /api/pathways/abc': () => json(data),
    'GET /api/guide/available': json({ available: true }),
    'GET /api/guide/pathways/abc': () => json([]),
    'POST /api/guide/pathways/abc': () => reply.response,
    'GET /api/progress/review/due': json({ due: [], next_due_at: null, total_due: 0, learned: 0, boxes: [] }),
    ...routes,
  })
}

beforeEach(() => useAuthStore.setState({ token: 't', user: { username: 'amina' } }))

const opener = () => screen.findByRole('button', { name: 'Ask the guide' })
const box = () => screen.getByRole('textbox', { name: 'Your question' })
const send = () => screen.getByRole('button', { name: 'Send' })
const panel = () => screen.getByRole('dialog', { name: 'Ask the guide' })
const say = (...events) => act(async () => events.forEach(([type, data]) => reply.event(type, data)))

async function open(path = '/p/abc/step/2') {
  const view = renderApp(path)
  await view.user.click(await opener())
  await screen.findByRole('dialog', { name: 'Ask the guide' })
  return view
}

async function ask(text = 'What are loops?') {
  const view = await open()
  await view.user.type(box(), text)
  await view.user.click(send())
  return view
}

describe('who sees the guide', () => {
  const absent = async () => {
    await act(async () => new Promise((resolve) => setTimeout(resolve, 50)))
    expect(screen.queryByRole('button', { name: 'Ask the guide' })).not.toBeInTheDocument()
  }

  it.each([
    ['there is no model', { 'GET /api/guide/available': json({ available: false }) }, pathway()],
    ['the pathway is someone else’s', {}, pathway({ owned_by_me: false, progress: null })],
    ['the pathway is still building', { 'GET /api/pathways/abc/stream': () => stream().response }, pathway({ status: 'building' })],
  ])('not when %s', async (_, routes, data) => {
    serve(routes, data)
    renderApp('/p/abc/step/2')
    await absent()
  })

  it('not off a pathway card', async () => {
    serve()
    renderApp('/pathways')
    await absent()
  })
})

describe('the panel', () => {
  it('takes focus, closes with Escape and gives focus back', async () => {
    serve()
    const { user } = await open()
    expect(within(panel()).getByRole('heading', { name: 'Ask the guide' })).toHaveFocus()
    expect(panel()).toHaveTextContent('Links and books are checked. The advice is written by AI and can be wrong.')
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(await opener()).toHaveFocus()
  })

  it('covers the page on a phone, so nothing behind it can be reached', async () => {
    device.setWidth(360)
    serve()
    await open()
    expect(document.getElementById('main')).toHaveAttribute('inert')
  })

  it('sits beside the page on a wide screen', async () => {
    serve()
    await open()
    expect(document.getElementById('main')).not.toHaveAttribute('inert')
  })

  it('offers three questions about the open step, which fill the box without sending', async () => {
    const api = serve()
    const { user } = await open()
    const examples = within(await screen.findByRole('list', { name: 'Example questions' })).getAllByRole('button')
    expect(examples).toHaveLength(3)
    for (const example of examples) expect(example).toHaveTextContent('Loops')
    await user.click(screen.getByRole('button', { name: 'Explain Loops with a simpler example' }))
    expect(box()).toHaveValue('Explain Loops with a simpler example')
    expect(box()).toHaveFocus()
    expect(api.of('POST', '/api/guide/pathways/abc')).toHaveLength(0)
  })

  it('shows the earlier conversation instead of the examples', async () => {
    serve({
      'GET /api/guide/pathways/abc': () =>
        json([
          { role: 'user', content: 'Where next?', created_at: '2026-12-01T10:00:00Z' },
          { role: 'assistant', content: `Read ${GOOD}`, links: [{ url: GOOD, verified: true }], books: [] },
        ]),
    })
    await open()
    expect(await screen.findByText('Where next?')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /docs\.example\/loops/ })).toHaveAttribute('href', GOOD)
    expect(screen.queryByRole('list', { name: 'Example questions' })).not.toBeInTheDocument()
  })
})

describe('a reply', () => {
  it('shows tokens as they arrive, and makes links only once checked', async () => {
    const api = serve()
    await ask()
    expect(send()).toBeDisabled()
    expect(box()).toHaveValue('')
    await say(['token', { text: `See ${GOOD} and [this page](${BAD})` }])
    expect(panel()).toHaveTextContent(`See ${GOOD}`)
    expect(within(panel()).queryByRole('link')).not.toBeInTheDocument()
    expect(panel()).not.toHaveTextContent('not verified')

    await say(['done', {
      message_id: 'm1',
      links: [{ url: GOOD, verified: true }, { url: BAD, verified: false }],
      books: [
        { title: 'Fluent Python', author: 'Luciano Ramalho', verified: true, url: 'https://openlibrary.org/works/1' },
        { title: 'Loops of the Ancients', author: 'A. Nobody', verified: false },
      ],
    }])
    expect(within(panel()).getByRole('link', { name: /docs\.example\/loops/ })).toHaveAttribute('href', GOOD)
    expect(within(panel()).queryByRole('link', { name: /this page/ })).not.toBeInTheDocument()
    expect(panel()).toHaveTextContent(`this page (${BAD}) not verified`)
    expect(within(panel()).getByRole('link', { name: /Fluent Python/ })).toHaveAttribute('href', 'https://openlibrary.org/works/1')
    expect(within(panel()).queryByRole('link', { name: /Ancients/ })).not.toBeInTheDocument()
    expect(panel()).toHaveTextContent('Loops of the Ancients by A. Nobody not verified')
    expect(api.of('POST', '/api/guide/pathways/abc')[0].body).toEqual({ message: 'What are loops?', include_notes: false, step_id: 's2' })
  })

  it('sends notes only when ticked', async () => {
    const api = serve()
    const { user } = await open()
    const notes = screen.getByRole('checkbox', { name: 'Include my notes' })
    expect(notes).not.toBeChecked()
    expect(notes).toHaveAccessibleDescription('Sends your journal entries for this pathway to the AI.')
    await user.click(notes)
    await user.type(box(), 'hi{Enter}')
    await waitFor(() => expect(api.of('POST', '/api/guide/pathways/abc')[0].body.include_notes).toBe(true))
  })

  it("shows the guide's message when it couldn't answer", async () => {
    serve()
    await ask()
    await say(['error', { message: "The guide couldn't answer this time. Your question is saved; try again." }])
    expect(await screen.findByRole('alert')).toHaveTextContent('Your question is saved')
    expect(panel()).toHaveTextContent('What are loops?')
    expect(box()).toHaveValue('')
  })

  it.each([
    ['ends early', () => reply.close()],
    ['breaks', () => reply.drop()],
  ])('puts the question back when the stream %s', async (_, cut) => {
    serve()
    await ask()
    await say(['token', { text: 'Half a' }])
    await act(async () => cut())
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(DROPPED)
    expect(screen.getByRole('log')).not.toContainElement(alert) // by the box, never scrolled out of sight
    expect(box()).toHaveValue('What are loops?')
    expect(panel()).not.toHaveTextContent('Half a')
    expect(send()).toBeEnabled()
  })

  it('shows a question once when it is asked again after its reply was lost', async () => {
    serve({ 'GET /api/guide/pathways/abc': () => json([{ role: 'user', content: 'What are loops?' }]) })
    const { user } = await open()
    await screen.findByText('What are loops?')
    await user.type(box(), 'What are loops?{Enter}')
    expect(within(screen.getByRole('log')).getAllByText('What are loops?')).toHaveLength(1)
    await say(['token', { text: 'Repeats.' }], ['done', { message_id: 'm', links: [], books: [] }])
    expect(within(screen.getByRole('log')).getAllByText('What are loops?')).toHaveLength(1)
    expect(panel()).toHaveTextContent('Repeats.')
  })

  it('puts the question back when it could not be sent', async () => {
    serve({ 'POST /api/guide/pathways/abc': json({ detail: 'The guide needs a Groq key or a local Ollama.' }, 503) })
    await ask()
    expect(await screen.findByRole('alert')).toHaveTextContent('needs a Groq key')
    expect(box()).toHaveValue('What are loops?')
  })
})

describe('rich text', () => {
  const show = (text, links) => render(<div>{richText(text, links)}</div>).container

  it('makes paragraphs, lists, bold and code', () => {
    const out = show('Intro **bold** and `range(3)`.\n\n- one\n- two\n\n1. first\n2. second\n\n```python\nfor i in x:\n    pass\n```', [])
    expect(out.querySelector('strong')).toHaveTextContent('bold')
    expect(out.querySelector('p code')).toHaveTextContent('range(3)')
    expect([...out.querySelectorAll('ul li')].map((li) => li.textContent)).toEqual(['one', 'two'])
    expect([...out.querySelectorAll('ol li')].map((li) => li.textContent)).toEqual(['first', 'second'])
    expect(out.querySelector('pre').textContent).toBe('for i in x:\n    pass')
  })

  it('shows italics and rules, not their marks, and leaves sums alone', () => {
    const out = show('the *Loops* lesson\n\n---\n\n2 * 3 * 4', [])
    expect(out.querySelector('em')).toHaveTextContent('Loops')
    expect(out.querySelector('hr')).not.toBeNull()
    expect(out).toHaveTextContent('2 * 3 * 4')
    expect(out).not.toHaveTextContent('---')
  })

  it('shows maths without its LaTeX markers', () => {
    const out = show('It is \\(O(n^2)\\), not \\[O(n)\\].\n\n$$\nO(\\log n)\n$$\n\n- **$$n$$** steps', [])
    expect(out.textContent).toContain('It is O(n^2), not O(n).')
    expect(out.textContent).toContain('O(\\log n)')
    expect(out.querySelector('li strong')).toHaveTextContent(/^n$/)
    expect(out.textContent).not.toMatch(/\$\$|\\[()[\]]/)
  })

  it('leaves those marks alone inside code, and a single dollar anywhere', () => {
    const code = 'grep "\\(a\\)" $$'
    const out = show(`It costs $5, \`$$\` is the shell's id.\n\n\`\`\`sh\n${code}\n\`\`\`\n\n- x\n  \`\`\`\n  \\[1\\]\n  \`\`\``, [])
    expect(out.textContent).toContain('It costs $5')
    expect(out.querySelector('p code')).toHaveTextContent('$$')
    expect([...out.querySelectorAll('pre')].map((pre) => pre.textContent)).toEqual([code, '\\[1\\]'])
  })

  it('takes the fence\'s own indent off code inside a list', () => {
    const out = show('- loop\n  ```\n  for i in x:\n      pass\n  ```', [])
    expect(out.querySelector('pre').textContent).toBe('for i in x:\n    pass')
  })

  it('keeps the numbering when a list is split by code', () => {
    const out = show('1. first\n\n```\nx\n```\n\n2. second', [])
    expect(out.querySelectorAll('ol')[1]).toHaveAttribute('start', '2')
  })

  it('shows markup as text and never links a javascript URL', () => {
    const out = show('<img src=x onerror=alert(1)> [click](javascript:alert(1))', [
      { url: 'javascript:alert(1)', verified: true },
    ])
    expect(out.querySelector('img, a')).toBeNull()
    expect(out).toHaveTextContent('<img src=x onerror=alert(1)>')
  })

  it('leaves the punctuation around a link out of it', () => {
    const out = show(`Read (${GOOD}).`, [{ url: GOOD, verified: true }])
    expect(out.querySelector('a')).toHaveAttribute('href', GOOD)
    expect(out.textContent.replace(' (opens in a new tab)', '')).toBe(`Read (${GOOD}).`)
  })

  describe('a table that comes anyway', () => {
    const table = [
      '| Notation | Example | Grows |',
      '|---|:---:|---|',
      '| `O(1)` | ```python\\ndef first(xs):\\n    return xs[0]\\n``` | **not at all** |',
      '| O(n) | `for x in xs:\\n    print("a\\nb")` | with n<br>one by one |',
    ].join('\n')

    it('is a block for each row, one "header: value" per line, with no pipes', () => {
      const out = show(`Compare:\n\n${table}\n\nThat is all.`, [])
      const rows = [...out.querySelectorAll('[data-row]')]
      expect(rows).toHaveLength(2)
      expect(rows[0].children[0]).toHaveTextContent('Notation: O(1)')
      expect(rows[0].children[0].querySelector('code')).toHaveTextContent('O(1)')
      expect(rows[0].children[2].textContent).toBe('Grows: not at all')
      expect(rows[0].querySelector('strong')).toHaveTextContent('not at all')
      expect(out.textContent).not.toMatch(/\||```|<br>/)
      expect(out).toHaveTextContent('That is all.')
    })

    it('shows code as code, with \\n as real line breaks outside quotes', () => {
      const [first, second] = show(table, []).querySelectorAll('[data-row]')
      expect(first.querySelector('pre').textContent).toBe('def first(xs):\n    return xs[0]')
      expect(second.querySelector('pre').textContent).toBe('for x in xs:\n    print("a\\nb")')
      expect(second.lastElementChild.textContent).toBe('Grows: with n\none by one')
    })

    it('keeps a pipe that is inside code or escaped, and reads a table without edge pipes', () => {
      const out = show('Op | Meaning\n--- | ---\n`a || b` | either \\| both', [])
      expect(out.querySelector('[data-row] code')).toHaveTextContent('a || b')
      expect(out).toHaveTextContent('Meaning: either | both')
    })

    it('shows no pipes while only the header has arrived', () => {
      const out = show('| Notation | Example |\n|--', null)
      expect(out.textContent).not.toContain('|')
    })
  })

  it.each([
    ['bare', `See <${GOOD}>.`],
    ['as a link address', `See [the lesson](<${GOOD}>).`],
  ])('leaves the angle brackets off an address written %s', (_, text) => {
    const out = show(text, [{ url: GOOD, verified: true }])
    expect(out.querySelector('a')).toHaveAttribute('href', GOOD)
    expect(out.textContent).not.toMatch(/[<>]/)
  })

})
