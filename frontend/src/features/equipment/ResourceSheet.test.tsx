// @vitest-environment jsdom
/**
 * The add-resource sheet branches its payload three ways (machinery / storage / crew). Same
 * regression shape as the booking sheet: render the real sheet, press the real buttons, assert the
 * request body each kind sends.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { ResourceSheet } from './MyResourcesPage'

const h = vi.hoisted(() => ({ api: vi.fn(), role: { current: 'machinery_provider' } }))
vi.mock('../../lib/api', () => ({ api: h.api }))
vi.mock('../../lib/auth', () => ({ useAuth: () => ({ user: { role: h.role.current } }) }))
// Leaflet needs a real layout engine; the map is replaced by a control that picks a point.
vi.mock('../../components/LazyMap', () => ({
  MapView: ({ onPick }: { onPick: (lat: number, lng: number) => void }) => (
    <button type="button" onClick={() => onPick(19.99, 73.79)}>pick-point</button>
  ),
}))

const CATEGORIES = [
  { code: 'tractor', name: 'Tractor', kind: 'machinery' },
  { code: 'cold_storage', name: 'Cold storage', kind: 'storage' },
  { code: 'harvest_labour', name: 'Harvest labour', kind: 'labour' },
]

function Host() {
  const [open, setOpen] = useState(true)
  return open ? <ResourceSheet onClose={() => setOpen(false)} /> : null
}

async function fill(role: string, category: string, capacity?: string) {
  h.role.current = role
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <ToastProvider><Host /></ToastProvider>
    </QueryClientProvider>,
  )
  const select = (await screen.findByLabelText(i18n.t('equipment.category'))) as HTMLSelectElement
  await waitFor(() => expect(select.querySelector(`option[value="${category}"]`)).not.toBeNull())
  fireEvent.change(select, { target: { value: category } })
  fireEvent.change(document.getElementById('r-name')!, { target: { value: 'Thing' } })
  if (capacity !== undefined) fireEvent.change(await screen.findByLabelText(/./, { selector: '#r-cap' }), { target: { value: capacity } })
  const next = () => fireEvent.click(screen.getByRole('button', { name: i18n.t('farms.next') }))
  next()
  fireEvent.change(document.getElementById('r-rate')!, { target: { value: '250' } })
  next()
  fireEvent.click(await screen.findByText('pick-point'))
  fireEvent.click(screen.getByRole('button', { name: i18n.t('equipment.save') }))
  await waitFor(() => expect(h.api.mock.calls.some((c) => c[1]?.method === 'POST')).toBe(true))
  return h.api.mock.calls.find((c) => c[1]?.method === 'POST')![1].body as Record<string, unknown>
}

describe('ResourceSheet submit body', () => {
  beforeEach(async () => {
    localStorage.clear()
    h.api.mockReset()
    h.api.mockImplementation((path: string) => Promise.resolve(path.includes('categories') ? CATEGORIES : {}))
    await i18n.changeLanguage('en')
  })
  afterEach(cleanup)

  it('a machine sends a rate unit and no capacity', async () => {
    const body = await fill('machinery_provider', 'tractor')
    expect(body).toMatchObject({ category: 'tractor', rate: '250', rate_unit: 'hour' })
    expect('capacity_quantity' in body).toBe(false)
    expect('capacity_unit' in body).toBe(false)
  })

  it('storage sends its capacity in tonnes', async () => {
    const body = await fill('machinery_provider', 'cold_storage', '120')
    expect(body).toMatchObject({ capacity_quantity: '120', capacity_unit: 'tonne' })
  })

  it('a crew sends its size in heads and is always priced per head per day', async () => {
    const body = await fill('labour_provider', 'harvest_labour', '15')
    expect(body).toMatchObject({
      category: 'harvest_labour', rate_unit: 'head_day', capacity_quantity: '15', capacity_unit: 'head',
    })
  })
})
