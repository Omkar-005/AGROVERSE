import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'

type Call = { url: string; key: string | null }
let calls: Call[] = []

function mockFetch(plan: Array<'drop' | 'ok' | 'conflict'>) {
  calls = []
  const queue = [...plan]
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit) => {
      const headers = (init.headers ?? {}) as Record<string, string>
      calls.push({ url, key: headers['Idempotency-Key'] ?? null })
      const step = queue.shift() ?? 'ok'
      if (step === 'drop') throw new TypeError('network down')
      if (step === 'conflict') return new Response(JSON.stringify({ code: 'x', detail: 'no' }), { status: 409 })
      return new Response(JSON.stringify({ id: 'o1' }), { status: 201 })
    }),
  )
}

beforeEach(() => {
  vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {}, removeItem: () => {} })
})
afterEach(() => vi.unstubAllGlobals())

describe('market mutations are retry-safe by default', () => {
  it('reuses one key across a dropped connection and a retry of the same intent', async () => {
    mockFetch(['drop', 'ok'])
    const body = { listing: 'l1', quantity: '4' }
    await expect(api('/market/orders/', { method: 'POST', body })).rejects.toThrow()
    await api('/market/orders/', { method: 'POST', body })
    expect(calls).toHaveLength(2) // both calls were really made
    expect(calls[0].key).toBeTruthy()
    expect(calls[1].key).toBe(calls[0].key)
  })

  it('uses a fresh key once the first intent succeeded', async () => {
    mockFetch(['ok', 'ok'])
    const body = { listing: 'l1', quantity: '4' }
    await api('/market/orders/', { method: 'POST', body })
    await api('/market/orders/', { method: 'POST', body })
    expect(calls).toHaveLength(2)
    expect(calls[0].key).toBeTruthy()
    expect(calls[1].key).not.toBe(calls[0].key)
  })

  it('keeps the key after a server refusal, and a changed payload is a new intent', async () => {
    mockFetch(['conflict', 'ok', 'ok'])
    const a = { listing: 'l1', quantity: '4' }
    await expect(api('/market/orders/', { method: 'POST', body: a })).rejects.toThrow()
    await api('/market/orders/', { method: 'POST', body: a })
    await api('/market/orders/', { method: 'POST', body: { ...a, quantity: '5' } })
    expect(calls).toHaveLength(3)
    expect(calls[1].key).toBe(calls[0].key)
    expect(calls[2].key).not.toBe(calls[0].key)
  })

  it('sends no automatic key for reads or for non-market writes, and respects an explicit key', async () => {
    mockFetch(['ok', 'ok', 'ok'])
    await api('/market/orders/')
    await api('/farms/', { method: 'POST', body: { name: 'x' } })
    await api('/market/orders/', { method: 'POST', body: {}, idempotencyKey: 'mine' })
    expect(calls).toHaveLength(3)
    expect(calls[0].key).toBeNull()
    expect(calls[1].key).toBeNull()
    expect(calls[2].key).toBe('mine')
  })
})
