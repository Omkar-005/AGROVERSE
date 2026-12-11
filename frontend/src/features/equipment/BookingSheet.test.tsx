// @vitest-environment jsdom
/**
 * Regression: every crew booking from the UI failed because the sheet sent `quantity` only for
 * storage. This renders the real sheet, fills it in, presses the real buttons and asserts the
 * request body each resource kind sends. If the quantity rule regresses, this fails.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import '../../lib/i18n'
import i18n from '../../lib/i18n'
import { BookingSheet } from './BookingSheet'
import type { Resource } from './types'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ api }))

/** The page that owns the sheet unmounts it on close, as the real equipment page does. */
function Host({ resource }: { resource: Resource }) {
  const [r, setR] = useState<Resource | null>(resource)
  return <BookingSheet resource={r} onClose={() => setR(null)} />
}

const base: Resource = {
  id: 'res-1', owner_id: 'o', owner_name: 'Owner', category: 'tractor', category_kind: 'machinery',
  name: 'Thing', description: '', location: { type: 'Point', coordinates: [73.8, 19.9] },
  district: 'Nashik', rate: '600.00', rate_unit: 'hour', capacity_quantity: null,
  capacity_unit: null, is_active: true, is_demo_data: false, distance_km: null,
}
const KINDS: Record<string, Resource> = {
  machinery: base,
  storage: { ...base, category: 'cold_storage', category_kind: 'storage', rate_unit: 'day', capacity_quantity: '100.000', capacity_unit: 'quintal' },
  crew: { ...base, category: 'harvest_labour', category_kind: 'labour', rate_unit: 'head_day', capacity_quantity: '15.000', capacity_unit: 'head' },
}

const booked = () => api.mock.calls.find((c) => c[0] === '/equipment/bookings/' && c[1]?.method === 'POST')
const quoted = () => api.mock.calls.find((c) => String(c[0]).endsWith('/quote/'))

async function submit(resource: Resource, quantity?: string) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <MemoryRouter><ToastProvider><Host resource={resource} /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.change(document.getElementById('b-from')!, { target: { value: '2026-12-12T09:00' } })
  fireEvent.change(document.getElementById('b-to')!, { target: { value: '2026-12-14T17:00' } })
  if (quantity !== undefined) fireEvent.change(document.getElementById('b-qty')!, { target: { value: quantity } })
  fireEvent.click(screen.getByRole('button', { name: i18n.t('equipment.review') }))
  fireEvent.click(await screen.findByRole('button', { name: i18n.t('equipment.sendRequest') }))
  await waitFor(() => expect(booked()).toBeDefined())
  return booked() as [string, { method: string; body: Record<string, unknown>; idempotencyKey: string }]
}

describe('BookingSheet submit body', () => {
  beforeEach(async () => {
    localStorage.clear()
    api.mockReset()
    api.mockResolvedValue({})
    await i18n.changeLanguage('en')
  })
  afterEach(cleanup)

  it('a crew booking sends the number of workers as quantity', async () => {
    const [path, opts] = await submit(KINDS.crew, '10')
    expect(path).toBe('/equipment/bookings/')
    expect(opts.method).toBe('POST')
    expect(opts.body.resource).toBe('res-1')
    expect(opts.body.quantity).toBe('10')
    expect(opts.idempotencyKey).toBeTruthy()
  })

  it('a storage booking sends the quantity to store', async () => {
    const [, opts] = await submit(KINDS.storage, '40')
    expect(opts.body.quantity).toBe('40')
  })

  it('a machinery booking sends no quantity at all', async () => {
    const [, opts] = await submit(KINDS.machinery)
    expect('quantity' in opts.body).toBe(false)
  })

  it('crew and storage refuse to continue without a quantity', async () => {
    for (const kind of ['crew', 'storage']) {
      render(
        <QueryClientProvider client={new QueryClient()}>
          <MemoryRouter><ToastProvider><Host resource={KINDS[kind]} /></ToastProvider></MemoryRouter>
        </QueryClientProvider>,
      )
      fireEvent.change(document.getElementById('b-from')!, { target: { value: '2026-12-12T09:00' } })
      fireEvent.change(document.getElementById('b-to')!, { target: { value: '2026-12-14T17:00' } })
      fireEvent.click(screen.getByRole('button', { name: i18n.t('equipment.review') }))
      expect(screen.queryByRole('button', { name: i18n.t('equipment.sendRequest') })).toBeNull()
      cleanup()
      localStorage.clear()
    }
    expect(api).not.toHaveBeenCalled()
  })

  it('the review step asks the server to price a crew by workers, and a machine without', async () => {
    await submit(KINDS.crew, '10')
    expect(quoted()![1].body.quantity).toBe('10')
    cleanup()
    localStorage.clear()
    api.mockClear()
    await submit(KINDS.machinery)
    expect('quantity' in quoted()![1].body).toBe(false)
  })
})
