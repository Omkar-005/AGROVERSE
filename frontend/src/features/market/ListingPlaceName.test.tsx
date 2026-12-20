// @vitest-environment jsdom
/** Buyers read a place name on each listing card, never coordinates. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { ListingsPage } from './ListingsPage'

const h = vi.hoisted(() => ({ api: vi.fn() }))
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api: h.api }))
vi.mock('../../lib/auth', () => ({ useAuth: () => ({ user: { role: 'agri_buyer' } }) }))
vi.mock('../../components/LazyMap', () => ({ MapView: () => null, PlacePicker: () => null }))

const card = (id: string, name: string) => ({
  id, crop: 'onion', status: 'open', grade: 'B', quantity: '10.000', available_quantity: '10.000',
  unit: 'quintal', price_per_unit: '1800.00', location: { type: 'Point', coordinates: [73.9768, 19.8481] },
  location_name: name, is_demo_data: false, farmer_name: 'Asha', photos: [],
})
const wrap = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><ToastProvider><ListingsPage /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )

beforeEach(async () => {
  h.api.mockReset()
  h.api.mockImplementation(async (path: string) => {
    if (path.startsWith('/market/crops/')) return []
    return {
      count: 2, next: null, previous: null,
      results: [card('a', 'Pangri, Sinnar Taluka, Nashik District'), card('b', '')],
    }
  })
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('listing card location', () => {
  it('shows the place name, and a plain "not named" note when there is none, never coordinates', async () => {
    wrap()
    expect(await screen.findByText('Pangri, Sinnar Taluka, Nashik District')).toBeTruthy() // presence first
    expect(screen.getByText(i18n.t('listings.placeUnnamed'))).toBeTruthy()
    expect(i18n.t('listings.placeUnnamed')).not.toBe('listings.placeUnnamed')
    expect(document.body.textContent).not.toMatch(/\d{2}\.\d{3,}/) // no 19.84810-style coordinates
  })
  it('has the "not named" text in Marathi and Hindi too', async () => {
    for (const lng of ['mr', 'hi']) {
      await i18n.changeLanguage(lng)
      expect(i18n.t('listings.placeUnnamed')).toMatch(/[\u0900-\u097F]/)
    }
  })
})
