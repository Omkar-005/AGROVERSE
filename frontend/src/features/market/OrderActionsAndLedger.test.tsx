// @vitest-environment jsdom
/** Order actions sit in thumb reach, cancel sits far from them, and the payment sheet counts the advance. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { OrderDetailPage } from './OrderDetailPage'
import type { Order } from './types'

const h = vi.hoisted(() => ({ api: vi.fn(), role: 'agri_buyer' }))
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api: h.api }))
vi.mock('../../lib/auth', () => ({ useAuth: () => ({ user: { role: h.role } }) }))

const base = {
  id: 'o1', buyer_name: 'Demo Buyer', status: 'confirmed', total_amount: '7600.00', payment_status: 'unpaid',
  amount_declared: '0.00', amount_remaining: '7600.00', main_path: ['pending', 'confirmed', 'dispatched', 'delivered', 'completed'],
  transitions: [], lines: [], events: [], payments: [], delivery: null, is_demo_data: false, created_at: '2026-12-10T10:00:00Z',
  advance_percent: 0, advance_amount: '0.00', advance_received_at: null, seller_contact_phone: null,
}
const T = (action: string, actor = 'seller') => ({ action, to_status: 'x', actor })
const order = (o: Partial<Record<string, unknown>>) => ({ ...base, ...o }) as unknown as Order

const mount = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter initialEntries={['/orders/o1']}>
        <ToastProvider><Routes><Route path="/orders/:id" element={<OrderDetailPage />} /></Routes></ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
const serve = (o: Order) => h.api.mockImplementation(async () => o)
const name = (a: string) => i18n.t('orders.action.' + a)

beforeEach(async () => { h.api.mockReset(); h.role = 'agri_buyer'; await i18n.changeLanguage('en') })
afterEach(cleanup)

// role, order state, the confirming actions expected in the thumb bar, whether Cancel is offered
const CASES: [string, Partial<Record<string, unknown>>, string[], boolean][] = [
  ['farmer', { status: 'pending', transitions: [T('confirm'), T('cancel', 'either')] }, [name('confirm')], true],
  ['farmer', { status: 'confirmed', transitions: [T('dispatch'), T('cancel', 'either')], advance_percent: 20, advance_amount: '1520.00' },
    [name('dispatch'), i18n.t('orders.advance.markReceived')], true],
  ['farmer', { status: 'dispatched', transitions: [T('deliver')] }, [name('deliver')], false],
  ['agri_buyer', { status: 'pending', transitions: [T('cancel', 'either')] }, [], true],
  ['agri_buyer', { status: 'confirmed', transitions: [T('cancel', 'either')] }, [i18n.t('payments.record')], true],
  ['agri_buyer', { status: 'delivered', transitions: [T('complete', 'buyer')] }, [name('complete'), i18n.t('payments.record')], false],
]

describe('order actions are in thumb reach for every role', () => {
  it.each(CASES.map((c, i) => [i, ...c]))('case %i: %s %o', async (_i, role, state, bar, hasCancel) => {
    h.role = role as string
    serve(order(state as Record<string, unknown>))
    mount()
    await screen.findByText(i18n.t('orders.total')) // presence first: the page rendered
    const thumb = screen.queryByTestId('order-thumb-actions')
    if ((bar as string[]).length === 0) expect(thumb).toBeNull()
    else {
      expect(thumb).toBeTruthy()
      expect(thumb!.className).toContain('fixed') // floats on a phone
      for (const label of bar as string[]) {
        const btn = within(thumb!).getByRole('button', { name: label })
        expect(btn).toBeTruthy()
      }
    }
    const cancel = screen.queryByTestId('order-cancel')
    expect(!!cancel).toBe(hasCancel)
    if (cancel) {
      expect(screen.getByRole('button', { name: name('cancel') })).toBeTruthy() // it is there, in its own card
      if (thumb) {
        expect(within(thumb).queryByRole('button', { name: name('cancel') })).toBeNull() // never beside the confirming ones
        expect(thumb.compareDocumentPosition(cancel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      }
    }
  })

  it('has no confirming action outside the bar (no stray inline copies)', async () => {
    h.role = 'farmer'
    serve(order({ status: 'confirmed', transitions: [T('dispatch')], advance_percent: 20, advance_amount: '1520.00' }))
    mount()
    const thumb = await screen.findByTestId('order-thumb-actions')
    for (const label of [name('dispatch'), i18n.t('orders.advance.markReceived')]) {
      const all = screen.getAllByRole('button', { name: label })
      expect(all).toHaveLength(1)
      expect(thumb.contains(all[0])).toBe(true)
    }
  })

  it('keeps dispatch disabled in the bar until both transport fields have text', async () => {
    h.role = 'farmer'
    serve(order({ status: 'confirmed', transitions: [T('dispatch')] }))
    mount()
    const thumb = await screen.findByTestId('order-thumb-actions')
    const btn = within(thumb).getByRole('button', { name: name('dispatch') }) as HTMLButtonElement
    expect(btn.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText(i18n.t('orders.transporter')), { target: { value: 'Patil' } })
    fireEvent.change(screen.getByLabelText(i18n.t('orders.vehicle')), { target: { value: 'MH15' } })
    expect(btn.disabled).toBe(false)
  })
})

describe('payment sheet and ledger', () => {
  const buyerOrder = (o: Partial<Record<string, unknown>>) =>
    order({ status: 'confirmed', advance_percent: 20, advance_amount: '1520.00', transitions: [], ...o })

  it('says the advance is not yet confirmed, and counts nothing for it, when the farmer has not marked it', async () => {
    serve(buyerOrder({}))
    mount()
    const open = await screen.findByRole('button', { name: i18n.t('payments.record') })
    fireEvent.click(open)
    const note = await screen.findByTestId('advance-unconfirmed')
    expect(note.textContent).toContain('Advance ₹1,520 not yet confirmed by the farmer')
    expect(document.body.textContent).toContain('Remaining: ₹7,600') // the full total is still open
    expect(document.body.textContent).not.toMatch(/\b(payments|orders)\.[A-Za-z]+/)
  })

  it('shows the remaining after the advance, and no warning, once the farmer marked it', async () => {
    serve(buyerOrder({
      advance_received_at: '2026-12-20T10:00:00Z', amount_declared: '1520.00', amount_remaining: '6080.00', payment_status: 'partial',
      payments: [{ id: 'p1', amount: '1520.00', method: 'direct', is_advance: true, upi_reference: '', acknowledged_at: '2026-12-20T10:00:00Z', created_at: '2026-12-20T10:00:00Z' }],
    }))
    mount()
    expect((await screen.findAllByText(/Advance \(paid directly\)/)).length).toBeGreaterThan(0) // the ledger line, labelled
    fireEvent.click(screen.getByRole('button', { name: i18n.t('payments.record') }))
    expect(await screen.findByLabelText(i18n.t('payments.amount'))).toBeTruthy() // the sheet is open
    expect(document.body.textContent).toContain('Remaining: ₹6,080')
    expect(screen.queryByTestId('advance-unconfirmed')).toBeNull()
  })

  it.each(['mr', 'hi'])('has the ledger and sheet wording in %s with no raw keys', async (lng) => {
    await i18n.changeLanguage(lng)
    serve(buyerOrder({}))
    mount()
    fireEvent.click(await screen.findByRole('button', { name: i18n.t('payments.record') }))
    const note = await screen.findByTestId('advance-unconfirmed')
    expect(note.textContent).toMatch(/[\u0900-\u097F]/)
    expect(document.body.textContent).not.toMatch(/\b(payments|orders)\.[A-Za-z]+/)
  })
})
