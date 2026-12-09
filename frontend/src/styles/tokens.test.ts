import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const css = readFileSync(new URL('./tokens.css', import.meta.url), 'utf8')
const token = (n: string) => {
  const m = css.match(new RegExp(`--${n}:\\s*(#[0-9a-fA-F]{6})`))
  if (!m) throw new Error(`token --${n} missing`)
  return m[1]
}
function lum(hex: string) {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}
const ratio = (a: string, b: string) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

// [foreground, background]: every text pairing the UI uses.
const TEXT_PAIRS: [string, string][] = [
  ['ink', 'cream'], ['ink', 'paper'], ['ink', 'wheat'], ['ink', 'tint-info'], ['ink', 'tint-ok'], ['ink', 'tint-warn'],
  ['paper', 'field'], ['paper', 'chilli'], ['paper', 'sky'],
  ['field', 'cream'], ['field', 'paper'], ['field', 'tint-ok'],
  ['soil', 'cream'], ['soil', 'tint-warn'], ['muted', 'cream'], ['muted', 'paper'],
  ['chilli', 'paper'], ['chilli', 'cream'], ['chilli', 'tint-err'],
]

describe('design tokens', () => {
  it.each(TEXT_PAIRS)('%s on %s is at least 4.5:1', (fg, bg) => {
    expect(ratio(token(fg), token(bg))).toBeGreaterThanOrEqual(4.5)
  })
  it('documents the pairs that must NOT carry text', () => {
    expect(ratio(token('paper'), token('wheat'))).toBeLessThan(4.5) // so gold buttons use ink
    expect(ratio(token('paper'), token('leaf'))).toBeLessThan(4.5) // so leaf is decorative only
  })
})
