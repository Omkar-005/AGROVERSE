/**
 * Fail the build if a screen would cost more than CLAUDE.md allows.
 *
 * The budget is 300 KB of JS + CSS transferred per screen and 200 KB of fonts on first load.
 * "Transferred" means gzip, so that is what is measured, not the raw file size.
 *
 * Presence before absence: a budget check that finds no files passes trivially, which is exactly
 * how a broken build would sail through. So it asserts the expected chunks exist and that the
 * total is plausible BEFORE it checks anything is under a limit.
 */
import { gzipSync } from 'node:zlib'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const DIST = fileURLToPath(new URL('../dist/', import.meta.url))
const ASSETS = join(DIST, 'assets')
const FONTS = join(DIST, 'fonts')

const KB = 1024
const SCREEN_BUDGET = 300 * KB
const FONT_BUDGET = 200 * KB

const gz = (path) => gzipSync(readFileSync(path)).length
const sizes = {}
for (const name of readdirSync(ASSETS)) {
  if (name.endsWith('.js') || name.endsWith('.css')) sizes[name] = gz(join(ASSETS, name))
}

const by = (prefix) => {
  const hit = Object.keys(sizes).find((n) => n.startsWith(prefix))
  return hit ? sizes[hit] : 0
}
const css = Object.entries(sizes)
  .filter(([n]) => n.endsWith('.css'))
  .reduce((a, [, v]) => a + v, 0)

const problems = []
const required = ['index-', 'vendor-react', 'vendor-i18n', 'vendor-query', 'vendor-forms']
for (const prefix of required) {
  if (!by(prefix)) problems.push(`expected a ${prefix}* chunk and found none`)
}
if (Object.keys(sizes).length < 10) {
  problems.push(`only ${Object.keys(sizes).length} asset files - the build looks truncated`)
}
if (css === 0) problems.push('no CSS in the build')
if (problems.length) {
  console.error('Bundle budget check could not run:\n  ' + problems.join('\n  '))
  process.exit(2)
}

// Every screen pays for the entry chunk, the framework, i18n, data fetching and the CSS.
const base = by('index-') + by('vendor-react') + by('vendor-i18n') + by('vendor-query') + css
const screens = {
  'read-only screen': base,
  'a screen with a form': base + by('vendor-forms'),
  'a screen with the map': base + by('MapView'),
  'a form and the map': base + by('vendor-forms') + by('MapView'),
}

let fonts = 0
try {
  for (const name of readdirSync(FONTS)) {
    // woff2 is already compressed; gzipping again would understate what is transferred.
    if (name.endsWith('.woff2')) fonts += statSync(join(FONTS, name)).size
  }
} catch {
  problems.push('no fonts directory')
}

const row = (label, bytes, budget) =>
  `  ${label.padEnd(26)} ${(bytes / KB).toFixed(1).padStart(7)} KB / ${budget / KB} KB` +
  (bytes > budget ? '   OVER' : '')

console.log('Bundle budget (gzip, as transferred):')
for (const [label, bytes] of Object.entries(screens)) console.log(row(label, bytes, SCREEN_BUDGET))
console.log(row('fonts, first load', fonts, FONT_BUDGET))

const over = Object.entries(screens).filter(([, b]) => b > SCREEN_BUDGET)
if (fonts > FONT_BUDGET) over.push(['fonts', fonts])
if (over.length) {
  console.error(`\nOver budget: ${over.map(([l]) => l).join(', ')}. See CLAUDE.md.`)
  process.exit(1)
}
console.log('\nWithin budget.')
