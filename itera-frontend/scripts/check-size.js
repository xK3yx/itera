// Fails when the JavaScript a first visit must load (the entry and what it imports statically) is too big.
// Run after a build: node scripts/check-size.js [limit in KB, gzipped]
import { readFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'

const LIMIT_KB = Number(globalThis.process.argv[2] ?? 200)
const dist = new URL('../dist/', import.meta.url)
const manifest = JSON.parse(readFileSync(new URL('.vite/manifest.json', dist), 'utf8'))

const files = new Set()
const seen = new Set()
function take(name) {
  if (seen.has(name)) return
  seen.add(name)
  const chunk = manifest[name]
  files.add(chunk.file)
  chunk.imports?.forEach(take) // dynamicImports are the lazy routes: not counted
}
Object.keys(manifest).filter((name) => manifest[name].isEntry).forEach(take)
if (!files.size) throw new Error('No entry in the build manifest')

const kb = [...files].reduce((sum, file) => sum + gzipSync(readFileSync(new URL(file, dist))).length, 0) / 1000
console.log(`Initial JS: ${kb.toFixed(1)} KB gzipped (limit ${LIMIT_KB} KB)`)
if (kb > LIMIT_KB) globalThis.process.exit(1)
