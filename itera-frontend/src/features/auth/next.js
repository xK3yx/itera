// Where to go after signing in: only ever a path on this site.
export function safeNext(next) {
  // No "//host", and nothing with a backslash or control character, which browsers rewrite into one.
  const local = next && next.startsWith('/') && !next.startsWith('//') && !/[\\\p{Cc}]/u.test(next)
  return local ? next : '/pathways'
}

export const isRecall = (path) => /^\/p\/[^/]+\/step\/\d+\/recall$/.test(path)
