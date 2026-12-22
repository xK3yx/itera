// The side panel where the learner asks about the pathway they are on.
import { shownTitle } from '../../lib/stepTitle'
import { useEffect, useId, useRef, useState } from 'react'
import { useGuide } from '../../hooks/useGuide'
import { richText } from '../../lib/richText'
import Button from '../../ui/Button'
import ExternalLink from '../../ui/ExternalLink'
import Notice from '../../ui/Notice'

const QUESTION_MAX = 2000

const examples = (title) => [
  `Explain ${title} with a simpler example`,
  `How can I practise ${title} for 20 minutes?`,
  `What is one more free resource for ${title}?`,
]

function Books({ books }) {
  return (
    <ul aria-label="Books" className="mt-2 grid gap-1 border-t border-line pt-2">
      {books.map((book) => (
        <li key={`${book.title}/${book.author}`}>
          {book.verified && book.url ? (
            <ExternalLink href={book.url}>
              {book.title} by {book.author}
            </ExternalLink>
          ) : (
            <>
              {book.title} by {book.author} <span className="text-muted">not verified</span>
            </>
          )}
        </li>
      ))}
    </ul>
  )
}

// `links` is null while the reply is still arriving.
function Message({ role, content, links, books }) {
  if (role === 'user') {
    return (
      <div className="ml-6 bg-tab px-3 py-2">
        <span className="sr-only">You asked: </span>
        <p className="whitespace-pre-wrap">{content}</p>
      </div>
    )
  }
  return (
    <div>
      <span className="sr-only">The guide: </span>
      {richText(content, links)}
      {books?.length > 0 && <Books books={books} />}
    </div>
  )
}

export default function GuidePanel({ pid, step, open, onClose }) {
  const id = useId()
  const { conversation, pending, error, send } = useGuide(pid)
  const [question, setQuestion] = useState('')
  const [notes, setNotes] = useState(false)
  const heading = useRef(null)
  const box = useRef(null)
  const log = useRef(null)
  const messages = conversation.data ?? []
  const ready = Boolean(conversation.data)

  useEffect(() => {
    if (open) heading.current.focus()
  }, [open])
  // Follows the newest words.
  useEffect(() => {
    log.current.scrollTop = log.current.scrollHeight
  }, [messages.length, pending?.reply, open])

  const submit = async (event) => {
    event.preventDefault()
    const asked = question.trim()
    if (!asked || pending || !ready) return
    setQuestion('')
    box.current.focus()
    if (!(await send(asked, notes, step?.id))) setQuestion((typed) => (typed ? `${asked}\n${typed}` : asked))
  }

  const keys = (event) => {
    if (event.key === 'Escape') {
      event.stopPropagation() // the phone menu underneath stays open, so focus has its button to go back to
      onClose()
    }
  }

  return (
    <div
      role="dialog"
      aria-labelledby={`${id}-title`}
      hidden={!open}
      tabIndex={-1}
      onKeyDown={keys}
      className="fixed inset-0 z-30 flex flex-col bg-surface focus:outline-none wide:left-auto wide:w-104 wide:border-l wide:border-line"
    >
      <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
        <h2 id={`${id}-title`} ref={heading} tabIndex={-1} className="text-lg font-bold focus:outline-none">
          Ask the guide
        </h2>
        <Button variant="outline" onClick={onClose}>
          Close
        </Button>
      </header>

      <div ref={log} role="log" aria-busy={Boolean(pending)} className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-4">
        {conversation.isLoading && <p className="text-muted">Opening your conversation…</p>}
        {conversation.error && (
          <Notice tone="error">
            {conversation.error.message}{' '}
            <button type="button" onClick={() => conversation.refetch()} className="underline">
              Try again
            </button>
          </Notice>
        )}
        {ready && !messages.length && !pending && step && (
          <div>
            <p className="text-muted">
              Ask about step {step.position}, {shownTitle(step.title, step.position)}, or anything else on this pathway.
            </p>
            <ul aria-label="Example questions" className="mt-3 grid gap-2">
              {examples(shownTitle(step.title, step.position)).map((text) => (
                <li key={text}>
                  <button
                    type="button"
                    onClick={() => {
                      setQuestion(text)
                      box.current.focus()
                    }}
                    className="min-h-11 w-full border border-field px-3 py-2 text-left hover:bg-tab"
                  >
                    {text}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {messages.map((message, n) => (
          <Message key={n} {...message} />
        ))}
        {pending && (
          <>
            {!(messages.at(-1)?.role === 'user' && messages.at(-1).content === pending.question) && (
              <Message role="user" content={pending.question} />
            )}
            {pending.reply ? (
              <Message role="assistant" content={pending.reply} links={null} />
            ) : (
              <p className="text-muted">The guide is replying…</p>
            )}
          </>
        )}
      </div>

      <form onSubmit={submit} className="border-t border-line px-4 py-3">
        {/* By the box, where the question comes back to: in the log it can be scrolled out of sight. */}
        {error && (
          <Notice tone="error" className="mb-3">
            {error}
          </Notice>
        )}
        <label htmlFor={`${id}-question`} className="block font-bold">
          Your question
        </label>
        <textarea
          id={`${id}-question`}
          ref={box}
          rows={2}
          maxLength={QUESTION_MAX}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            // Enter sends; Shift+Enter, or Enter while composing a character, does not.
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event)
          }}
          className="mt-1 field-sizing-content max-h-40 w-full resize-none border border-field bg-surface px-3 py-2 text-base"
        />
        <div className="mt-2 flex items-start justify-between gap-3">
          <div>
            <label className="flex min-h-11 items-center gap-2">
              <input
                type="checkbox"
                checked={notes}
                onChange={(event) => setNotes(event.target.checked)}
                aria-describedby={`${id}-notes`}
                className="size-4 accent-action"
              />
              Include my notes
            </label>
            <p id={`${id}-notes`} className="text-[0.8125rem] text-muted">
              Sends your journal entries for this pathway to the AI.
            </p>
          </div>
          <Button type="submit" disabled={Boolean(pending) || !ready || !question.trim()}>
            Send
          </Button>
        </div>
        <p className="mt-2 text-[0.8125rem] text-muted">Links and books are checked. The advice is written by AI and can be wrong.</p>
      </form>
    </div>
  )
}
