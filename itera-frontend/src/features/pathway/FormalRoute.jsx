// The real route for a skill that needs a degree or licence. Not a card: no rules, no red.
import { useId, useState } from 'react'
import { useMediaQuery, WIDE } from '../../lib/media'
import { read, write } from '../../lib/storage'
import ExternalLink from '../../ui/ExternalLink'
import { ChevronIcon } from '../../ui/icons'

const KEY = 'itera-route-closed'

export default function FormalRoute({ pid, route, collapsed }) {
  const wide = useMediaQuery(WIDE)
  const [chosen, setChosen] = useState(null) // what the learner did on this visit
  const open = chosen ?? (wide && !collapsed && !read(KEY, []).includes(pid))
  const id = useId()

  const toggle = () => {
    setChosen(!open)
    const others = read(KEY, []).filter((other) => other !== pid)
    write(KEY, open ? [...others, pid] : others)
  }

  return (
    <section aria-labelledby={id} className="border border-line bg-surface">
      <h2 className="text-base font-bold">
        <button id={id} type="button" aria-expanded={open} onClick={toggle} className="flex min-h-12 w-full items-center justify-between gap-3 px-4 text-left text-link wide:px-5">
          {collapsed ? 'Want this formally?' : 'Formal route'}
          <ChevronIcon open={open} />
        </button>
      </h2>
      {open && (
        <div className="flex flex-col gap-3 px-4 pb-4 wide:px-5">
          <p>{route.summary}</p>
          <ol className="flex list-decimal flex-col gap-1 pl-5">
            {route.ladder.map((rung) => (
              <li key={rung.step}>
                <span className="font-mono text-sm font-bold">{rung.step}</span>
                {rung.detail && <span className="text-muted"> {rung.detail}</span>}
              </li>
            ))}
          </ol>
          {route.naming_notes?.map((note) => (
            <p key={note}>{note}</p>
          ))}
          {route.licence_note && <p>{route.licence_note}</p>}
          <ul className="flex flex-wrap gap-x-4 text-sm">
            {route.sources.map((source) => (
              <li key={source.url}>
                <ExternalLink href={source.url}>{source.title}</ExternalLink>
              </li>
            ))}
          </ul>
          <p className="text-[0.8125rem] text-muted">Routes and names differ by country.</p>
        </div>
      )}
    </section>
  )
}
