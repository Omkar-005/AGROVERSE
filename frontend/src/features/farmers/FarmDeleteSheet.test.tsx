// @vitest-environment jsdom
/** D-09: the delete sheet names the farm and does not repeat its own title as body text. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { FarmsPage } from './FarmsPage'

const h = vi.hoisted(() => ({ api: vi.fn() }))
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api: h.api }))
vi.mock('../../lib/auth', () => ({ useAuth: () => ({ user: { role: 'farmer' } }) }))
vi.mock('../../components/LazyMap', () => ({ MapView: () => null, PlacePicker: () => null }))

const farm = {
  id: 'f1', name: 'Shivar North Plot', location: { type: 'Point', coordinates: [74, 19.8] },
  area: '2.5', area_unit: 'acre', irrigation_source: '', is_demo_data: false, farmer_name: 'x',
}
beforeEach(async () => {
  h.api.mockReset()
  h.api.mockImplementation(async () => ({ count: 1, next: null, previous: null, results: [farm] }))
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

async function openDelete() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><ToastProvider><FarmsPage /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
  await screen.findByText('Shivar North Plot')
  fireEvent.click(screen.getByRole('button', { name: i18n.t('common.delete') }))
}

describe('farm delete sheet', () => {
  for (const lng of ['en', 'mr', 'hi']) {
    it(`names the farm and says the title once (${lng})`, async () => {
      await i18n.changeLanguage(lng)
      await openDelete()
      const title = i18n.t('farms.deleteTitle')
      expect(await screen.findByText(title)).toBeTruthy() // presence first: the sheet is open
      expect(screen.getAllByText(title)).toHaveLength(1) // no repeated line
      const body = screen.getByText((txt) => txt.includes('Shivar North Plot') && txt !== 'Shivar North Plot')
      expect(body).toBeTruthy()
      expect(i18n.t('farms.deleteBody', { name: 'Shivar North Plot' })).toContain('Shivar North Plot')
    })
  }
})
