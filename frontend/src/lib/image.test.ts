import { describe, expect, it } from 'vitest'
import { fitUnderBudget, PHOTO_BUDGET_BYTES } from './image'

/** A fake encoder: size grows with edge squared and quality, like a real JPEG. */
function fakeEncoder(sizeAt: (edge: number, q: number) => number) {
  const calls: Array<[number, number]> = []
  const encode = async (edge: number, q: number) => {
    calls.push([edge, q])
    return new Blob([new Uint8Array(sizeAt(edge, q))])
  }
  return { encode, calls }
}

describe('fitUnderBudget', () => {
  it('stops at the first encoding that fits, keeping the largest size and best quality', async () => {
    const { encode, calls } = fakeEncoder(() => 100_000)
    const out = await fitUnderBudget(encode)
    expect(out.size).toBe(100_000)
    expect(calls).toEqual([[1600, 0.82]])
  })

  it('lowers quality before shrinking the picture, then shrinks', async () => {
    // Big at 1600 for every quality, fine once the edge is 1200.
    const { encode, calls } = fakeEncoder((edge) => (edge >= 1600 ? 900_000 : 200_000))
    const out = await fitUnderBudget(encode)
    expect(out.size).toBeLessThanOrEqual(PHOTO_BUDGET_BYTES)
    expect(calls.length).toBeGreaterThan(4) // all four qualities tried at 1600 first
    expect(calls.slice(0, 4).every(([e]) => e === 1600)).toBe(true)
    expect(calls[4][0]).toBe(1200)
  })

  it('gives up gracefully when nothing fits: returns the smallest attempt, never throws', async () => {
    const { encode, calls } = fakeEncoder(() => 5_000_000)
    const out = await fitUnderBudget(encode)
    expect(calls.length).toBeGreaterThan(4) // it really searched
    expect(out.size).toBe(5_000_000)
    expect(Math.min(...calls.map(([e]) => e))).toBeGreaterThanOrEqual(640)
  })
})
