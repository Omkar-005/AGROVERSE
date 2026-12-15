// @vitest-environment jsdom
import { beforeAll, describe, expect, it } from 'vitest'
import i18n from './i18n'
import { ApiError, errorMessages } from './api'

beforeAll(async () => {
  await i18n.changeLanguage('mr')
})

describe('errorMessages translates DRF field errors by code', () => {
  it('translates known codes and keeps the numbers', () => {
    const err = new ApiError(400, {
      quantity: ['Ensure this value is less than or equal to 5.'],
      crop: ['This field is required.'],
      _codes: { quantity: ['max_value'], crop: ['required'] },
    })
    const msgs = errorMessages(err)
    expect(msgs).toHaveLength(2) // presence first: both errors came out
    expect(msgs.join(' ')).toContain('5')
    expect(msgs.join(' ')).not.toMatch(/Ensure|This field/) // no English leaked
    expect(msgs.join(' ')).toMatch(/[ऀ-ॿ]/) // Devanagari
  })

  it('keeps the specific English sentence for codes it must not replace, and never prints _codes', () => {
    const err = new ApiError(400, {
      image: ['Only JPEG or PNG photos are accepted.'],
      _codes: { image: ['invalid'] },
    })
    const msgs = errorMessages(err)
    expect(msgs).toEqual(['image: Only JPEG or PNG photos are accepted.'])
  })

  it('still reads the old shape with no _codes', () => {
    const msgs = errorMessages(new ApiError(400, { detail: 'Not allowed.' }))
    expect(msgs).toEqual(['Not allowed.'])
  })
})
