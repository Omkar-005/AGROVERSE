// @vitest-environment node
/** D-03: the institution question's help text must not say "eligible" (the never-say-eligible rule). */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const load = (l: string) =>
  JSON.parse(readFileSync(join(process.cwd(), 'src', 'locales', `${l}.json`), 'utf8')) as {
    schemes: { questions: Record<string, string> }
  }

describe('institutional_holder_help', () => {
  for (const [lng, banned] of [['en', /eligible/i], ['hi', /पात्र/], ['mr', /पात्र/]] as const) {
    it(`is present and avoids the eligibility word in ${lng}`, () => {
      const text = load(lng).schemes.questions.institutional_holder_help
      expect(text.length).toBeGreaterThan(20) // presence first
      expect(text).not.toMatch(banned)
    })
  }
  it('uses the "may not suit" wording', () => {
    expect(load('en').schemes.questions.institutional_holder_help).toMatch(/may not suit/)
  })
})
