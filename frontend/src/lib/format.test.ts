import { describe, expect, it } from 'vitest'
import { fromLocalInput, money, qty, toLocalInput } from './format'

describe('money', () => {
  it('groups the Indian way and drops .00', () => {
    expect(money('64800.00')).toBe('64,800')
    expect(money('1800.00')).toBe('1,800')
    expect(money('1234567.50')).toBe('12,34,567.50')
    expect(money('999')).toBe('999')
    expect(money('0.00')).toBe('0')
    expect(money('12.5')).toBe('12.50')
  })
  it('never loses precision on large exact values', () => {
    expect(money('99999999999.99')).toBe('99,99,99,99,999.99')
  })
})

describe('qty', () => {
  it('trims trailing zeros', () => {
    expect(qty('10.000')).toBe('10')
    expect(qty('5.500')).toBe('5.5')
    expect(qty('0.125')).toBe('0.125')
    expect(qty('100')).toBe('100')
  })
})

import { dateOfTimestamp, dateOnly } from './format'
describe('dateOnly', () => {
  it('formats a calendar date without shifting the day, Latin digits', () => {
    expect(dateOnly('2027-01-08', 'en')).toMatch(/^8 Jan 2027$/)
    expect(dateOnly('2027-01-08', 'mr')).toMatch(/^8 .+ 2027$/)
    expect(dateOnly('2027-01-01', 'hi')).toMatch(/^1 .+ 2027$/)
  })
  it('passes through anything that is not a date', () => {
    expect(dateOnly('soon', 'en')).toBe('soon')
  })
})

describe('datetime-local helpers', () => {
  it('round-trips through the device time zone', () => {
    const iso = '2026-12-20T06:30:00.000Z'
    expect(fromLocalInput(toLocalInput(iso))).toBe(iso)
  })
})

describe('dateOfTimestamp (D-02: "Answered on" must not show a raw ISO string)', () => {
  const stamp = '2026-12-11T10:00:00Z'
  it('turns a full timestamp into a date in each language, with no ISO leftovers', () => {
    for (const lng of ['en', 'mr', 'hi']) {
      const out = dateOfTimestamp(stamp, lng)
      expect(out.length).toBeGreaterThan(5) // presence first: something was rendered
      expect(out).toMatch(/2026/)
      expect(out).not.toMatch(/T\d|Z$|\d{4}-\d{2}-\d{2}/)
    }
    expect(dateOfTimestamp(stamp, 'en')).toMatch(/^\d{1,2} Dec 2026$/)
  })
  it('names the month in the active language', () => {
    expect(dateOfTimestamp(stamp, 'mr')).not.toBe(dateOfTimestamp(stamp, 'en'))
    expect(dateOfTimestamp(stamp, 'mr')).toMatch(/[\u0900-\u097F]/)
    expect(dateOfTimestamp(stamp, 'hi')).toMatch(/[\u0900-\u097F]/)
  })
  it('returns nothing, not "Invalid Date", for rubbish', () => {
    expect(dateOfTimestamp('soon', 'en')).toBe('')
  })
})
