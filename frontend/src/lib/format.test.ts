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

import { dateOnly } from './format'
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
