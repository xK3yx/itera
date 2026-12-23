// Server-sent events over fetch, so the guide can POST and both streams send the token.
import { request } from './api'

function parse(block) {
  let type
  const data = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) type = line.slice(6).trim()
    else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
    // anything else, such as ": ping", is not an event
  }
  if (!data.length) return null
  const event = JSON.parse(data.join('\n'))
  return { ...event, type: type || event.type }
}

export async function* sse(path, options) {
  const response = await request(path, { ...options, stream: true })
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      buffer += decoder.decode(value, { stream: true }).replaceAll('\r', '')
      const blocks = buffer.split('\n\n')
      buffer = blocks.pop()
      for (const block of blocks) {
        const event = parse(block)
        if (event) yield event
      }
    }
  } finally {
    reader.cancel().catch(() => {})
  }
}
