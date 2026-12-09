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
})
