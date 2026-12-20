// @vitest-environment jsdom
/** Contact phone and advance: what the farmer enters, and what the buyer sees and when. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { ConfirmOrderSheet, parsePercent, previewAdvance } from './ConfirmOrderSheet'
import { OrderDetailPage } from './OrderDetailPage'
import type { Order } from './types'

const h = vi.hoisted(() => ({ api: vi.fn(), role: 'agri_buyer' }))
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api: h.api }))
vi.mock('../../lib/auth', () => ({ useAuth: () => ({ user: { role: h.role } }) }))

const ORDER: Order = {
  id: 'o1', buyer_name: 'Demo Buyer', status: 'confirmed', total_amount: '7600.00', payment_status: 'unpaid',
  amount_declared: '0.00', amount_remaining: '7600.00', main_path: ['pending', 'confirmed', 'dispatched', 'delivered', 'completed'],
  transitions: [], lines: [], events: [], payments: [], delivery: null, is_demo_data: false, created_at: '2026-12-10T10:00:00Z',
  advance_percent: 20, advance_amount: '1520.00', advance_received_at: null, seller_contact_phone: '9876543210',
} as unknown as Order

const wrap = (ui: React.ReactElement, path = '/orders/o1') =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <ToastProvider><Routes><Route path="/orders/:id" element={ui} /><Route path="*" element={ui} /></Routes></ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
const serve = (o: Order) => h.api.mockImplementation(async () => o)
const RAW_KEY = /\b(orders|profile|payments|validation|common|apiErrors)\.[A-Za-z]+/

beforeEach(async () => { h.api.mockReset(); h.role = 'agri_buyer'; await i18n.changeLanguage('en') })
afterEach(cleanup)

describe('percentage rules', () => {
  it('accepts whole numbers 0 to 50 and nothing else', () => {
    expect([0, 1, 20, 50].map((n) => parsePercent(String(n)))).toEqual([0, 1, 20, 50]) // presence first
    for (const bad of ['', '51', '100', '-1', '7.5', 'abc', ' ']) expect(parsePercent(bad)).toBeNull()
  })
  it('previews the amount to the paisa, half up', () => {
    expect(previewAdvance('7600.00', 20)).toBe('1520.00')
    expect(previewAdvance('1000.05', 33)).toBe('330.02')
    expect(previewAdvance('0.05', 10)).toBe('0.01')
  })
})

describe('confirm sheet (farmer)', () => {
  it('sends the percentage as a field of the confirm action, never an amount, and blocks 51', async () => {
    h.api.mockResolvedValue({ ...ORDER })
    wrap(<ConfirmOrderSheet order={{ ...ORDER, status: 'pending' }} hasPhone onClose={() => {}} />)
    const input = (await screen.findByLabelText(i18n.t('orders.confirmSheet.percent'))) as HTMLInputElement
    expect(input.inputMode).toBe('numeric')
    expect(input.value).toBe('0') // default
    fireEvent.change(input, { target: { value: '20' } })
    expect((await screen.findByTestId('advance-preview')).textContent).toContain('₹1,520')
    fireEvent.change(input, { target: { value: '51' } })
    const confirm = screen.getByRole('button', { name: i18n.t('orders.action.confirm') }) as HTMLButtonElement
    expect(confirm.disabled).toBe(true)
    fireEvent.change(input, { target: { value: '20' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('orders.action.confirm') }))
    await waitFor(() => expect(h.api).toHaveBeenCalled())
    const [path, opts] = h.api.mock.calls[0]
    expect(path).toBe('/market/orders/o1/confirm/')
    expect(opts.method).toBe('POST')
    expect(opts.body).toEqual({ advance_percent: 20 }) // exactly this: no amount, no status
  })

  it.each(['en', 'mr', 'hi'])('shows the bank-linked phone hint in %s when no phone is saved, with no raw keys', async (lng) => {
    await i18n.changeLanguage(lng)
    wrap(<ConfirmOrderSheet order={{ ...ORDER, status: 'pending' }} hasPhone={false} onClose={() => {}} />)
    const hint = await screen.findByTestId('no-phone-hint') // presence first
    expect(hint.textContent).toContain(i18n.t('profile.contactPhoneHint'))
    expect(i18n.t('profile.contactPhoneHint').length).toBeGreaterThan(40)
    expect(document.body.textContent).not.toMatch(RAW_KEY)
    expect(document.body.textContent).not.toContain('{{')
    if (lng !== 'en') expect(hint.textContent).toMatch(/[\u0900-\u097F]/)
  })

  it('does not show the hint when a phone is already saved', async () => {
    wrap(<ConfirmOrderSheet order={{ ...ORDER, status: 'pending' }} hasPhone onClose={() => {}} />)
    expect(await screen.findByLabelText(i18n.t('orders.confirmSheet.percent'))).toBeTruthy() // the sheet is there
    expect(screen.queryByTestId('no-phone-hint')).toBeNull()
  })
})

describe('order page for the buyer', () => {
  it('shows the advance line and a tap-to-call link only after confirmation', async () => {
    serve(ORDER)
    wrap(<OrderDetailPage />)
    const card = await screen.findByTestId('advance-card')
    expect(card.textContent).toContain('Pay ₹1,520 advance (20% of ₹7,600)')
    const call = screen.getByRole('link', { name: /9876543210/ }) as HTMLAnchorElement
    expect(call.getAttribute('href')).toBe('tel:+919876543210')
    expect(call.className).toContain('btn') // 48px minimum height class
    expect(document.body.textContent).not.toMatch(RAW_KEY)
  })

  it('shows neither advance nor phone while the order is pending', async () => {
    serve({ ...ORDER, status: 'pending', advance_percent: 0, advance_amount: '0.00', seller_contact_phone: null })
    wrap(<OrderDetailPage />)
    expect(await screen.findByText(i18n.t('orders.total'))).toBeTruthy() // the page rendered
    expect(screen.queryByTestId('advance-card')).toBeNull()
    expect(document.body.innerHTML).not.toContain('9876543210')
    expect(document.querySelector('a[href^="tel:"]')).toBeNull()
  })

  it('shows no advance line when the percentage is 0', async () => {
    serve({ ...ORDER, advance_percent: 0, advance_amount: '0.00' })
    wrap(<OrderDetailPage />)
    expect(await screen.findByText(i18n.t('orders.total'))).toBeTruthy()
    expect(screen.queryByTestId('advance-card')).toBeNull()
  })

  it('says so, instead of a dead link, when the farmer gave no number', async () => {
    serve({ ...ORDER, seller_contact_phone: null })
    wrap(<OrderDetailPage />)
    expect((await screen.findByTestId('advance-card')).textContent).toContain(i18n.t('orders.advance.noPhone'))
    expect(document.querySelector('a[href^="tel:"]')).toBeNull()
  })
})

describe('advance received (farmer)', () => {
  it('is offered to the farmer only, calls the named action, and goes once marked', async () => {
    h.role = 'farmer'
    h.api.mockImplementation(async (path: string) =>
      path.endsWith('/advance-received/') ? { ...ORDER, advance_received_at: '2026-12-20T10:00:00Z' } : ORDER)
    wrap(<OrderDetailPage />)
    const btn = await screen.findByRole('button', { name: i18n.t('orders.advance.markReceived') })
    fireEvent.click(btn)
    await waitFor(() => expect(h.api.mock.calls.some((c) => c[0] === '/market/orders/o1/advance-received/')).toBe(true))
    const call = h.api.mock.calls.find((c) => c[0] === '/market/orders/o1/advance-received/')!
    expect(call[1].method).toBe('POST')
    await waitFor(() => expect(screen.queryByRole('button', { name: i18n.t('orders.advance.markReceived') })).toBeNull())
  })

  it('is not offered to the buyer', async () => {
    serve(ORDER)
    wrap(<OrderDetailPage />)
    expect(await screen.findByTestId('advance-card')).toBeTruthy()
    expect(screen.queryByRole('button', { name: i18n.t('orders.advance.markReceived') })).toBeNull()
  })
})

describe('mark dispatched (farmer)', () => {
  const dispatchable = { ...ORDER, advance_percent: 0, advance_amount: '0.00', transitions: [{ action: 'dispatch', to_status: 'dispatched', actor: 'seller' }] } as unknown as Order

  it('waits for the transporter and the vehicle number, then sends both', async () => {
    h.role = 'farmer'
    h.api.mockImplementation(async (path: string) => (path.endsWith('/dispatch/') ? { ...dispatchable, status: 'dispatched' } : dispatchable))
    wrap(<OrderDetailPage />)
    const btn = (await screen.findByRole('button', { name: i18n.t('orders.action.dispatch') })) as HTMLButtonElement // presence first
    expect(btn.disabled).toBe(true)
    expect(screen.getByTestId('dispatch-needs').textContent).toBe(i18n.t('orders.dispatchNeeds'))
    fireEvent.change(screen.getByLabelText(i18n.t('orders.transporter')), { target: { value: 'Patil Transport' } })
    expect(btn.disabled).toBe(true) // one field is not enough
    fireEvent.change(screen.getByLabelText(i18n.t('orders.vehicle')), { target: { value: '   ' } })
    expect(btn.disabled).toBe(true) // spaces are not a vehicle number
    fireEvent.change(screen.getByLabelText(i18n.t('orders.vehicle')), { target: { value: ' MH15AB1234 ' } })
    expect(btn.disabled).toBe(false)
    expect(screen.queryByTestId('dispatch-needs')).toBeNull()
    fireEvent.click(btn)
    await waitFor(() => expect(h.api.mock.calls.some((c) => c[0] === '/market/orders/o1/dispatch/')).toBe(true))
    const call = h.api.mock.calls.find((c) => c[0] === '/market/orders/o1/dispatch/')!
    expect(call[1].body).toEqual({ transporter: 'Patil Transport', vehicle_number: 'MH15AB1234' })
  })

  it('has the needs-details line in mr and hi with no raw keys', async () => {
    h.role = 'farmer'
    serve(dispatchable)
    for (const lng of ['mr', 'hi']) {
      await i18n.changeLanguage(lng)
      wrap(<OrderDetailPage />)
      const note = await screen.findByTestId('dispatch-needs')
      expect(note.textContent).toMatch(/[\u0900-\u097F]/)
      expect(document.body.textContent).not.toMatch(RAW_KEY)
      cleanup()
    }
  })
})
