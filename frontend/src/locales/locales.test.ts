import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import en from './en.json'
import hi from './hi.json'
import mr from './mr.json'

function flat(o: Record<string, unknown>, p = ''): Record<string, string> {
  return Object.entries(o).reduce<Record<string, string>>((acc, [k, v]) => {
    if (v && typeof v === 'object') Object.assign(acc, flat(v as Record<string, unknown>, `${p}${k}.`))
    else acc[`${p}${k}`] = String(v)
    return acc
  }, {})
}

describe('locales', () => {
  const E = flat(en), H = flat(hi), M = flat(mr)
  it('hi and mr have exactly the keys of en', () => {
    expect(Object.keys(H).sort()).toEqual(Object.keys(E).sort())
    expect(Object.keys(M).sort()).toEqual(Object.keys(E).sort())
  })
  it('no empty strings', () => {
    for (const set of [E, H, M]) for (const [k, v] of Object.entries(set)) expect(v.trim(), k).not.toBe('')
  })
  it('placeholders match across languages', () => {
    const ph = (s: string) => (s.match(/\{\{\w+\}\}/g) ?? []).sort().join()
    for (const k of Object.keys(E)) {
      expect(ph(H[k]), k).toBe(ph(E[k]))
      expect(ph(M[k]), k).toBe(ph(E[k]))
    }
  })
  it('has a label for each of the eight roles', () => {
    for (const r of ['farmer','fpo','agri_buyer','industrial_buyer','machinery_provider','labour_provider','scheme_admin','platform_admin'])
      expect(E[`roles.${r}`]).toBeTruthy()
  })
  it('every seeded resource category has a name in every language', () => {
    // The category codes come from the backend seed migrations: a new category with no
    // translation would otherwise show the raw key on screen (it did, for transport_vehicle).
    const dir = join(process.cwd(), '..', 'backend', 'khetisadhan', 'migrations')
    const codes = new Set<string>()
    for (const f of readdirSync(dir).filter((n) => /seed.*\.py$/.test(n))) {
      const src = readFileSync(join(dir, f), 'utf8')
      for (const m of src.matchAll(/\("([a-z_]+)", "[^"]+", "(?:machinery|storage|labour)"\)/g)) codes.add(m[1])
      for (const m of src.matchAll(/code="([a-z_]+)"/g)) codes.add(m[1])
    }
    expect(codes.size).toBeGreaterThanOrEqual(10)
    for (const [name, loc] of [['en', en], ['hi', hi], ['mr', mr]] as const) {
      const have = Object.keys((loc as { resourceCategories: Record<string, string> }).resourceCategories)
      expect(Object.fromEntries([...codes].filter((c) => !have.includes(c)).map((c) => [c, name]))).toEqual({})
    }
  })
})
