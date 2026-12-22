// The little markdown a guide reply uses, built from React elements: nothing in a reply is read as HTML.
import ExternalLink from '../ui/ExternalLink'

const URL = String.raw`https?:\/\/(?:(?!\]\()[^\s<>"'${'`'}])+`
const INLINE = new RegExp(
  [
    String.raw`${'`'}([^${'`'}]+)${'`'}`, // 1 code
    String.raw`\*\*(.+?)\*\*`, // 2 bold
    String.raw`\[([^\]]*)\]\(<?(https?:\/\/(?:[^\s()<>]|\([^\s()<>]*\))+)>?\)`, // 3 label, 4 its address
    `<(${URL})>`, // 5 address in angle brackets, which are not shown
    `(${URL})`, // 6 bare address
    String.raw`(?<![\w*])\*(?![\s*])([^*\n]+?)(?<!\s)\*(?![\w*])`, // 7 italic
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
    const [whole, code, bold, label, target, angled, bare, italic] = match
    const key = match.index
    const url = bare && trim(bare)
    out.push(text.slice(from, key))
    if (code) out.push(<code key={key} className="font-mono">{code}</code>)
    else if (bold) out.push(<strong key={key}>{inline(bold, verified)}</strong>)
    else if (italic) out.push(<em key={key}>{inline(italic, verified)}</em>)
    else out.push(address(target ?? angled ?? url, label, verified, key))
    from = key + (bare ? url.length : whole.length)
  }
  out.push(text.slice(from))
  return out
}

// A reply is asked not to use tables. One that comes anyway is shown a row at a time, without its pipes.
const RULE = /^(?=.*\|)(?=.*-)[\s|:-]+$/

// Splits a row at its pipes, but not at one that is escaped or inside code.
function cells(line) {
  const out = ['']
  let ticks = '' // the backticks that opened the code we are in
  for (const [part] of line.trim().matchAll(/\\\||`+|\||[^`|\\]+|\\/g)) {
    if (part === '|' && !ticks) out.push('')
    else {
      if (part[0] === '`') ticks = !ticks ? part : part === ticks ? '' : ticks
      out[out.length - 1] += part === '\\|' ? '|' : part
    }
  }
  // The pipes at the edges leave an empty cell each.
  if (line.trim().startsWith('|')) out.shift()
  if (out.length && !out.at(-1).trim()) out.pop()
  return out.map((cell) => cell.trim())
}

// A cell is one line, so its code has "\n" written out. One inside quotes is part of the code.
const lineBreaks = (code) =>
  code.replace(/("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\\n|<br\s*\/?>/gi, (_, quoted) => quoted ?? '\n')
const LANGUAGE = /^(?:python|py|javascript|js|typescript|java|c\+\+|cpp|c#|c|go|rust|sql|bash|sh|html|css|text)(?=\s|\\n|<br)/i

function codeBlock(code, key) {
  return (
    <pre key={key} className="mt-1 overflow-x-auto bg-tab p-2 font-mono text-[0.8125rem]">
      <code>{code}</code>
    </pre>
  )
}

function cell(text, verified) {
  // The odd parts are code: fenced, or in single backticks.
  return text.split(/(```[\s\S]*?(?:```|$)|`[^`]+`)/).map((part, i) => {
    if (i % 2 === 0) {
      const words = part.replace(/\\n|<br\s*\/?>/gi, '\n')
      return words && <span key={i} className="whitespace-pre-line">{inline(words, verified)}</span>
    }
    const fenced = part.startsWith('```')
    const body = fenced ? part.replace(/^```|```$/g, '').replace(LANGUAGE, '') : part.slice(1, -1)
    const code = lineBreaks(body).replace(/^ ?\n+|^ (?=\S)|\s+$/g, '')
    return fenced || code.includes('\n') ? codeBlock(code, i) : <code key={i} className="font-mono">{code}</code>
  })
}

function table(lines, verified, key) {
  const [head, ...rows] = lines.map(cells)
  // Still arriving.
  if (!rows.length) return <p key={key} className="mt-2 first:mt-0">{head.join(', ')}</p>
  return (
    <div key={key} className="mt-2 first:mt-0">
      {rows.map((row, r) => (
        <div key={r} data-row className="mt-2 border-t border-line pt-2 first:mt-0">
          {row.map((value, c) => (
            <div key={c}>
              {head[c] && <span className="font-bold">{inline(head[c], verified)}: </span>}
              {cell(value, verified)}
            </div>
          ))}
        </div>
      ))}
    </div>
  )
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
    // With no pipes at its edges, a table is only known by the line under its header.
    if (open?.type === 'p' && RULE.test(line) && open.lines.at(-1).includes('|')) {
      const header = open.lines.pop()
      if (!open.lines.length) out.pop()
      start({ type: 'table', lines: [header], bare: true })
      continue
    }
    if (line.trim().startsWith('|') || (open?.type === 'table' && open.bare && line.includes('|'))) {
      if (open?.type !== 'table') start({ type: 'table', lines: [] })
      if (!RULE.test(line)) open.lines.push(line)
      continue
    }
    if (open?.type === 'table') open = null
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

// Maths is asked for in plain text. LaTeX markers that come anyway are dropped, except inside code.
const CODE = /(```[\s\S]*?(?:```|$)|`[^`]+`)/
const unmarked = (text) =>
  text.split(CODE).map((part, i) => (i % 2 ? part : part.replace(/\\[()[\]]|\$\$/g, ''))).join('')

export function richText(text, links) {
  const verified = links ? new Set(links.filter((l) => l.verified && /^https?:\/\//.test(l.url)).map((l) => l.url)) : null
  return blocks(unmarked(text)).map((block, i) => {
    if (block.type === 'table') return block.lines.length ? table(block.lines, verified, i) : null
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
