// The little markdown a guide reply uses, built from React elements: nothing in a reply is read as HTML.
import ExternalLink from '../ui/ExternalLink'

const URL = String.raw`https?:\/\/(?:(?!\]\()[^\s<>"'${'`'}])+`
const INLINE = new RegExp(
  [
    String.raw`${'`'}([^${'`'}]+)${'`'}`, // 1 code
    String.raw`\*\*(.+?)\*\*`, // 2 bold
    String.raw`\[([^\]]*)\]\((https?:\/\/(?:[^\s()]|\([^\s()]*\))+)\)`, // 3 label, 4 its address
    `(${URL})`, // 5 bare address
    String.raw`(?<![\w*])\*(?![\s*])([^*\n]+?)(?<!\s)\*(?![\w*])`, // 6 italic
  ].join('|'),
  'g',
)

// The punctuation of the sentence around an address isn't part of it (as the API trims it).
function trim(url) {
  const count = (c) => url.split(c).length - 1
  while (url && ('.,;:!?*_]}'.includes(url.at(-1)) || (url.at(-1) === ')' && count('(') < count(')')))) url = url.slice(0, -1)
  return url
}

// `verified` is null while the reply streams: nothing is a link yet, and nothing has failed a check.
function address(url, label, verified, key) {
  if (verified?.has(url)) {
    return (
      <ExternalLink key={key} href={url} className="break-all">
        {label || url}
      </ExternalLink>
    )
  }
  return (
    <span key={key} className="break-all">
      {label && label !== url ? `${label} (${url})` : url}
      {verified && <span className="text-muted"> not verified</span>}
    </span>
  )
}

function inline(text, verified) {
  const out = []
  let from = 0
  for (const match of text.matchAll(INLINE)) {
    const [whole, code, bold, label, target, bare, italic] = match
    const key = match.index
    const url = bare && trim(bare)
    out.push(text.slice(from, key))
    if (code) out.push(<code key={key} className="font-mono">{code}</code>)
    else if (bold) out.push(<strong key={key}>{inline(bold, verified)}</strong>)
    else if (italic) out.push(<em key={key}>{inline(italic, verified)}</em>)
    else out.push(address(target ?? url, label, verified, key))
    from = key + (bare ? url.length : whole.length)
  }
  out.push(text.slice(from))
  return out
}

function blocks(text) {
  const out = []
  let open = null // the block still taking lines
  const start = (block) => out.push((open = block))
  for (const line of text.split('\n')) {
    const fence = line.match(/^(\s*)```/)
    if (open?.type === 'pre') {
      if (fence) open = null
      else open.lines.push(line.startsWith(open.indent) ? line.slice(open.indent.length) : line)
      continue
    }
    const bullet = line.match(/^\s*[-*]\s+(.*)/)
    const numbered = line.match(/^\s*(\d+)[.)]\s+(.*)/)
    const heading = line.match(/^#{1,6}\s+(.*)/)
    if (fence) start({ type: 'pre', lines: [], indent: fence[1] })
    else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      start({ type: 'hr', lines: [] })
      open = null
    }
    else if (bullet || numbered) {
      const type = bullet ? 'ul' : 'ol'
      if (open?.type !== type) start({ type, lines: [], start: numbered ? Number(numbered[1]) : undefined })
      open.lines.push(bullet ? bullet[1] : numbered[2])
    } else if (heading) {
      start({ type: 'heading', lines: [heading[1]] })
      open = null
    } else if (!line.trim()) open = null
    else if ((open?.type === 'ul' || open?.type === 'ol') && /^\s/.test(line)) open.lines.push(`${open.lines.pop()} ${line.trim()}`)
    else {
      if (open?.type !== 'p') start({ type: 'p', lines: [] })
      open.lines.push(line)
    }
  }
  return out
}

export function richText(text, links) {
  const verified = links ? new Set(links.filter((l) => l.verified && /^https?:\/\//.test(l.url)).map((l) => l.url)) : null
  return blocks(text).map((block, i) => {
    if (block.type === 'hr') return <hr key={i} className="mt-2 border-line" />
    if (block.type === 'pre') {
      return (
        <pre key={i} className="mt-2 overflow-x-auto bg-tab p-2 font-mono text-[0.8125rem] first:mt-0">
          <code>{block.lines.join('\n')}</code>
        </pre>
      )
    }
    if (block.type === 'ul' || block.type === 'ol') {
      const List = block.type
      return (
        <List key={i} start={block.start} className={`mt-2 pl-5 first:mt-0 ${List === 'ul' ? 'list-disc' : 'list-decimal'}`}>
          {block.lines.map((item, n) => (
            <li key={n}>{inline(item, verified)}</li>
          ))}
        </List>
      )
    }
    return (
      <p key={i} className={`mt-2 first:mt-0 ${block.type === 'heading' ? 'font-bold' : ''}`}>
        {inline(block.lines.join(' '), verified)}
      </p>
    )
  })
}
