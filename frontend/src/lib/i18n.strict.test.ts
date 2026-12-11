// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import i18n from './i18n'

/** In test mode a missing key throws instead of rendering the key (or English) on screen. */
describe('i18n strict mode', () => {
  it('throws on a key that exists nowhere', async () => {
    await i18n.changeLanguage('mr')
    expect(() => i18n.t('no.such.key')).toThrow(/Missing translation key: no\.such\.key/)
  })
  it('does not fall back to English for a missing mr key', async () => {
    await i18n.changeLanguage('mr')
    i18n.addResource('en', 'translation', 'probe.only_in_en', 'English only')
    expect(() => i18n.t('probe.only_in_en')).toThrow(/Missing translation key/)
  })
  it('lets an explicit defaultValue through (a deliberate fallback)', async () => {
    await i18n.changeLanguage('mr')
    expect(i18n.t('units.not_a_unit', { defaultValue: 'Fallback' })).toBe('Fallback')
  })
})
