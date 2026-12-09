import { describe, expect, it } from 'vitest'
import { money, qty } from './format'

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
