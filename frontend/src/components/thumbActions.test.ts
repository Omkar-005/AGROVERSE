// @vitest-environment node
/**
 * Every page whose main create/add button is passed to PageHeader must pass `thumbAction`, so the
 * button floats in thumb reach on a phone (CLAUDE.md: primary actions in the bottom third). A
 * status chip in `action` (OrderDetailPage) is not a create button and is exempt by name.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f)
    return statSync(p).isDirectory() ? walk(p) : p.endsWith('.tsx') && !p.includes('.test.') ? [p] : []
  })
}
const EXEMPT = ['OrderDetailPage.tsx']

describe('thumb-reach create buttons', () => {
  const files = walk(join(process.cwd(), 'src'))
  const headers = files.flatMap((f) =>
    [...readFileSync(f, 'utf8').matchAll(/<PageHeader\b[\s\S]*?\/>/g)].map((m) => ({ f, tag: m[0] })),
  )
  it('finds the PageHeader usages at all', () => {
    expect(headers.length).toBeGreaterThanOrEqual(15)
    expect(headers.some((h) => /thumbAction/.test(h.tag))).toBe(true) // the guard can see a pass
  })
  it('never leaves a create/add action in the top-right', () => {
    const bad = headers.filter((h) => /\baction=/.test(h.tag) && !/thumbAction/.test(h.tag) && !EXEMPT.some((e) => h.f.endsWith(e)))
    expect(bad.map((h) => h.f)).toEqual([])
  })
})
