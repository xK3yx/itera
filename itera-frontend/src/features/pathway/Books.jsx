import { bookTitle } from '../../lib/books'
import ExternalLink from '../../ui/ExternalLink'

// Open Library answers 404 for a cover it doesn't have; the book stands without one.
const coverUrl = (id) => `https://covers.openlibrary.org/b/id/${id}-M.jpg?default=false`

export default function Books({ books, pending }) {
  if (!books.length && !pending) return null
  return (
    <section aria-labelledby="books-title" className="mt-4">
      <h2 id="books-title" className="text-lg font-bold">
        Books
      </h2>
      {pending && !books.length ? (
        <p role="status" className="mt-2 text-muted">
          Looking for books…
        </p>
      ) : (
        <ul className="mt-2 grid gap-3 wide:grid-cols-2">
          {books.map((book) => (
            <li key={book.work_key} className="flex items-start gap-3 border border-line bg-surface p-3">
              {book.cover_id && (
                <img
                  src={coverUrl(book.cover_id)}
                  alt=""
                  width="48"
                  height="72"
                  loading="lazy"
                  onError={(event) => (event.currentTarget.hidden = true)}
                  className="h-18 w-12 shrink-0 object-cover"
                />
              )}
              <div className="min-w-0">
                <ExternalLink href={book.url} className="font-bold">
                  {bookTitle(book.title)}
                </ExternalLink>
                <p className="text-[0.8125rem] text-muted">{[book.authors.join(', '), book.year && `first published ${book.year}`].filter(Boolean).join(' · ')}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
