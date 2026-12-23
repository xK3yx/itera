import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { fakeApi, json } from './fakeApi'
import { renderApp } from './render'

const step = (position, fields) => ({
  id: `s${position}`, position, title: `Topic ${position}`, goal: `Goal ${position}`, hours: 3, book: null,
  resources: [], problem_sets: [], key_points: [`Point ${position}a`, `Point ${position}b`], ...fields,
})

const route = {
  summary: 'Nursing needs a licence.',
  ladder: [{ step: 'Diploma', detail: 'three years' }],
  naming_notes: ['Called RN in some places.'],
  licence_note: 'Register before practising.',
  sources: [{ title: 'Nursing council', url: 'https://council.example/nurses' }],
}

const pathway = (fields) => ({
  id: 'abc', skill: 'nursing', title: 'Nursing basics', kind: 'generated', status: 'ready', error: null,
  budget_note: 'About 12 weeks at 5 hours a week.', formal_route: route, formal_route_collapsed: true,
  before_you_start: [{ course_id: 'c0', title: 'Biology', url: 'https://bio.example' }],
  next_course: { title: 'Anatomy II', url: 'https://next.example' }, review_enabled: true, books_pending: false,
  owned_by_me: false, progress: null,
  books: [{ work_key: '/works/1', title: 'Care, 2nd edition', authors: ['A. Nurse'], year: 2001, url: 'https://openlibrary.org/works/1' }],
  steps: [
    step(1, {
      resources: [{ kind: 'video', title: 'Hand washing', url: 'https://video.example/1', source: 'WHO', note: 'short' }],
      problem_sets: [{ name: 'Quiz one', url: 'https://sets.example/1' }],
      book: { title: 'Care', url: 'https://openlibrary.org/works/2', chapter_note: 'chapter 2' },
    }),
    step(2, { problem_sets: [{ name: 'Watch a shift and note three things', task: true }] }),
    step(3),
  ],
  ...fields,
})

const serve = (data = pathway()) => fakeApi({ 'GET /api/pathways/abc': () => json(data) })
const title = () => screen.findByRole('heading', { level: 1, name: 'Nursing basics' })

describe('the print view', () => {
  it('holds the whole pathway, addresses written out, signed out', async () => {
    serve()
    renderApp('/p/abc/print')
    await title()
    const page = document.body
    for (const text of [
      'Learn Nursing', 'About 12 weeks at 5 hours a week.', 'Biology', 'https://bio.example', 'Nursing needs a licence.', 'Diploma',
      'three years', 'Called RN in some places.', 'Register before practising.', 'https://council.example/nurses',
      'Routes and names differ by country.', 'Goal 1', 'Point 1a', 'Point 1b', 'Point 3b', 'Hand washing', 'WHO',
      'https://video.example/1', 'Quiz one', 'https://sets.example/1', 'chapter 2', 'https://openlibrary.org/works/2',
      'Anatomy II', 'https://next.example', 'A. Nurse', 'first published 2001', 'https://openlibrary.org/works/1',
    ]) {
      expect(page).toHaveTextContent(text)
    }
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual([
      'Before you start', 'Want this formally?', '1. Topic 1', '2. Topic 2', '3. Topic 3', 'Where to go next', 'Books',
    ])
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(screen.queryByRole('banner')).not.toBeInTheDocument()
  })

  it('has the whole course on video', async () => {
    serve(pathway({ video_course: { title: 'Nursing, all lectures', url: 'https://www.youtube.com/playlist?list=PL9', channel: 'Ward TV' } }))
    renderApp('/p/abc/print')
    await title()
    expect(screen.getByRole('heading', { level: 2, name: 'Whole course on video' })).toBeInTheDocument()
    for (const text of ['Nursing, all lectures', 'Ward TV', 'https://www.youtube.com/playlist?list=PL9']) {
      expect(document.body).toHaveTextContent(text)
    }
  })

  it('does not put "Learn" before a request that starts with it', async () => {
    serve(pathway({ skill: 'learning nursing' }))
    renderApp('/p/abc/print')
    await title()
    expect(screen.getByText('Itera')).toBeInTheDocument()
    expect(document.body).not.toHaveTextContent('Learn learning')
  })

  it('gives problem sets and hands-on tasks an empty box, and a task no link', async () => {
    serve()
    renderApp('/p/abc/print')
    await title()
    const sets = within(screen.getByRole('list', { name: 'Problem sets' }))
    expect(sets.getByRole('listitem').querySelector('[data-box]')).not.toBeNull()
    const practice = within(screen.getByRole('list', { name: 'Practice' }))
    expect(practice.getByRole('listitem')).toHaveTextContent('Watch a shift and note three things')
    expect(practice.getByRole('listitem').querySelector('[data-box]')).not.toBeNull()
    expect(practice.queryByRole('link')).not.toBeInTheDocument()
  })

  it('has a Print button that stays off the paper', async () => {
    const print = vi.fn()
    vi.stubGlobal('print', print)
    serve()
    const { user } = renderApp('/p/abc/print')
    await title()
    const button = screen.getByRole('button', { name: 'Print' })
    expect(button.closest('.print\\:hidden')).not.toBeNull()
    await user.click(button)
    expect(print).toHaveBeenCalledOnce()
  })

  it('sends a pathway that is not ready back to its page', async () => {
    serve(pathway({ status: 'failed', error: 'no', steps: [] }))
    const { location } = renderApp('/p/abc/print')
    await vi.waitFor(() => expect(location.pathname).toMatch(/^\/p\/abc(\/|$)(?!print)/))
  })
})
