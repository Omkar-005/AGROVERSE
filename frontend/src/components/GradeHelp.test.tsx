// @vitest-environment jsdom
/** D-13: every grade has a one-line meaning in each language, and the guide says it is not a government grade. */
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import i18n from '../lib/i18n'
import { GradeHelp, GradeOptions, GRADES } from './GradeHelp'

afterEach(cleanup)

describe('grade descriptions', () => {
  for (const lng of ['en', 'mr', 'hi']) {
    it(`shows three meanings, three labelled options and the not-a-government-grade note (${lng})`, async () => {
      await i18n.changeLanguage(lng)
      render(<><select aria-label="g"><GradeOptions /></select><GradeHelp id="h" /></>)
      const opts = screen.getAllByRole('option')
      expect(opts).toHaveLength(3) // presence first
      expect(opts.map((o) => (o as HTMLOptionElement).value)).toEqual([...GRADES])
      for (const g of GRADES) {
        const meaning = i18n.t(`gradeHelp.${g}`)
        expect(meaning.length).toBeGreaterThan(15)
        expect(meaning).not.toBe(`gradeHelp.${g}`) // a missing key would echo itself
        expect(screen.getByText(meaning, { exact: false })).toBeTruthy()
        expect(i18n.t(`gradeHelp.opt${g}`).length).toBeGreaterThan(3)
      }
      expect(screen.getByText(i18n.t('gradeHelp.note'))).toBeTruthy()
      if (lng !== 'en') expect(i18n.t('gradeHelp.A')).toMatch(/[\u0900-\u097F]/)
    })
  }
})
