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
  // Identical in BOTH directions for every pair, so a key added to one language and forgotten in
  // another fails at once, and the message names the language and the key.
  it('the key sets are non-empty before they are compared (two empty sets would be equal)', () => {
    for (const [n, s] of [['en', E], ['hi', H], ['mr', M]] as const) {
      expect(Object.keys(s).length, `${n} has keys`).toBeGreaterThan(300)
    }
  })
  const gap = (a: Record<string, string>, b: Record<string, string>) => Object.keys(a).filter((k) => !(k in b)).sort()
  const pairs = [['en', E], ['hi', H], ['mr', M]] as const
  for (const [an, a] of pairs) {
    for (const [bn, b] of pairs) {
      if (an === bn) continue
      it(`every ${an} key exists in ${bn}`, () => {
        expect(gap(a, b), `keys in ${an} but missing from ${bn}`).toEqual([])
      })
    }
  }
  it('the three key sets are identical', () => {
    expect(Object.keys(H).sort()).toEqual(Object.keys(E).sort())
    expect(Object.keys(M).sort()).toEqual(Object.keys(E).sort())
    expect(Object.keys(E).length).toBeGreaterThan(300)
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
  it('every counted heading has both plural forms and no bare key', () => {
    // A bare key beats the plural forms in i18next, so "1 योजनांसाठी" (plural) would render for a
    // count of one. These are the keys the UI calls with a count.
    const counted = [
      'schemes.groups.potentially_eligible', 'schemes.groups.more_info_required',
      'schemes.groups.not_eligible', 'schemes.missingAnswers',
    ]
    for (const [name, set] of [['en', E], ['hi', H], ['mr', M]] as const)
      for (const k of counted) {
        expect(set[`${k}_one`], `${name}: ${k}_one`).toBeTruthy()
        expect(set[`${k}_other`], `${name}: ${k}_other`).toBeTruthy()
        expect(set[k], `${name}: ${k} must not exist as a bare key`).toBeUndefined()
        expect(set[`${k}_one`], `${name}: ${k}_one differs from _other`).not.toBe(set[`${k}_other`])
      }
  })

  it('every scheme question has all five strings in every language', () => {
    // Read the catalogue from Python, not from the locale files, so a question added in the
    // backend with no translation cannot hide by being absent from both sides.
    const src = readFileSync(join(process.cwd(), '..', 'backend', 'yojanamitra', 'questions.py'), 'utf8')
    const codes = [...src.matchAll(/code="([a-z0-9_]+)",\n\s+i18n_key=/g)].map((m) => m[1])
    expect(codes.length, 'no questions found in questions.py').toBeGreaterThanOrEqual(10)
    for (const [name, set] of [['en', E], ['hi', H], ['mr', M]] as const)
      for (const code of codes)
        for (const suffix of ['', '_help', '_pass', '_fail', '_unknown'])
          expect(set[`schemes.questions.${code}${suffix}`], `${name}: ${code}${suffix}`).toBeTruthy()
  })

  it('every family-scoped question names the family, in every language', () => {
    // PM-KISAN 4.1(b) excludes a FAMILY in which one or more members falls in a category. A
    // question that asks only about the person answering gets a truthful "no" from a farmer whose
    // spouse pays income tax, and that is a wrong PASS with money recoverable from them later.
    const src = readFileSync(join(process.cwd(), '..', 'backend', 'yojanamitra', 'questions.py'), 'utf8')
    const scoped = [...src.matchAll(/code="([a-z0-9_]+)",[\s\S]*?family_scoped=(True|False)/g)]
      .filter((m) => m[2] === 'True')
      .map((m) => m[1])
    expect(scoped.length, 'no family-scoped questions found').toBeGreaterThanOrEqual(5)
    const WORD = { en: 'family', mr: 'कुटुंब', hi: 'परिवार' }
    for (const [name, set] of [['en', E], ['hi', H], ['mr', M]] as const)
      for (const code of scoped) {
        const text = set[`schemes.questions.${code}`]
        expect(text, `${name}: schemes.questions.${code}`).toBeTruthy()
        expect(text, `${name}: ${code} must name the family`).toContain(WORD[name])
      }
  })

  it('every seeded scheme has a name, a summary, an apply route and its listed keys', () => {
    const src = readFileSync(join(process.cwd(), '..', 'backend', 'yojanamitra', 'management', 'commands', 'seed_schemes.py'), 'utf8')
    const blocks = src.split(/\n    \{\n/).slice(1)
    const list = (body: string, field: string) => {
      const m = body.match(new RegExp(`"${field}":\\s*\\[([^\\]]*)\\]`))
      return m ? [...m[1].matchAll(/"([a-z0-9_]+)"/g)].map((x) => x[1]) : []
    }
    let checked = 0
    for (const body of blocks) {
      const code = body.match(/"code":\s*"([a-z0-9_]+)"/)?.[1]
      if (!code) continue
      checked += 1
      for (const [name, set] of [['en', E], ['hi', H], ['mr', M]] as const) {
        for (const k of [`schemes.names.${code}`, `schemes.summaries.${code}`, `schemes.apply.${code}`])
          expect(set[k], `${name}: ${k}`).toBeTruthy()
        for (const b of list(body, 'benefits')) expect(set[`schemes.benefits.${code}.${b}`], `${name}: ${code}.${b}`).toBeTruthy()
        for (const d of list(body, 'documents')) expect(set[`schemes.documents.${d}`], `${name}: documents.${d}`).toBeTruthy()
        for (const u of list(body, 'unknowns')) expect(set[`schemes.unknowns.${code}.${u}`], `${name}: ${code}.${u}`).toBeTruthy()
      }
    }
    expect(checked, 'no schemes found in seed_schemes.py').toBeGreaterThanOrEqual(6)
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
