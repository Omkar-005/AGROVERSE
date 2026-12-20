// @vitest-environment jsdom
/**
 * D-12: a produce listing needs a photo before it can be opened. The draft card explains why the
 * Publish button is off, and the explanation is in the active language.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { ListingsPage } from './ListingsPage'

const h = vi.hoisted(() => ({ api: vi.fn(), photos: [] as { id: string }[] }))
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api: h.api }))
vi.mock('../../lib/auth', () => ({ useAuth: () => ({ user: { role: 'farmer' } }) }))
vi.mock('../../components/LazyMap', () => ({ MapView: () => null, PlacePicker: () => null }))

const draft = () => ({
  id: 'l1', crop: 'onion', status: 'draft', grade: 'B', quantity: '10.000', available_quantity: '10.000',
  unit: 'quintal', price_per_unit: '2000.00', location: { type: 'Point', coordinates: [74, 19.8] },
  is_demo_data: false, farmer_name: 'x', photos: h.photos,
})
const wrap = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><ToastProvider><ListingsPage /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )

beforeEach(async () => {
  h.photos = []
  h.api.mockReset()
  h.api.mockImplementation(async (path: string) => {
    if (path.startsWith('/market/crops/')) return []
    if (path.startsWith('/market/listings/')) return { count: 1, next: null, previous: null, results: [draft()] }
    return {}
  })
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('publish needs a photo', () => {
  it('disables Publish and says why while the draft has no photo', async () => {
    wrap()
    const publish = (await screen.findByRole('button', { name: /^Publish$/ })) as HTMLButtonElement // presence first
    expect(publish.disabled).toBe(true)
    const why = screen.getByText(i18n.t('photos.needOne'))
    expect(publish.getAttribute('aria-describedby')).toBe(why.id)
    expect(screen.getByRole('button', { name: /Photos \(0\).*Required/ })).toBeTruthy()
  })

  it('enables Publish once the draft has a photo, and the warning is gone', async () => {
    h.photos = [{ id: 'p1' }]
    wrap()
    const publish = (await screen.findByRole('button', { name: /^Publish$/ })) as HTMLButtonElement
    expect(publish.disabled).toBe(false)
    await waitFor(() => expect(screen.queryByText(i18n.t('photos.needOne'))).toBeNull())
  })

  it('shows the reason in Marathi', async () => {
    await i18n.changeLanguage('mr')
    wrap()
    expect(await screen.findByText(i18n.t('photos.needOne'))).toBeTruthy()
    expect(i18n.t('photos.needOne')).not.toBe('photos.needOne')
    expect(i18n.t('photos.needOne')).toMatch(/[\u0900-\u097F]/)
  })
})
