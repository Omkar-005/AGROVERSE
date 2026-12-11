// @vitest-environment jsdom
/** One sheet records payments for an order and for a booking; only the endpoint differs. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import i18n from '../lib/i18n'
import { PaymentSheet } from './PaymentSheet'
import { ToastProvider } from './ui/Toast'

const api = vi.hoisted(() => vi.fn())
vi.mock('../lib/api', () => ({ api }))

async function record(endpoint: string, remaining: string) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <ToastProvider><PaymentSheet endpoint={endpoint} remaining={remaining} invalidate={[['x']]} onClose={() => {}} /></ToastProvider>
    </QueryClientProvider>,
  )
  fireEvent.change(document.getElementById('p-method')!, { target: { value: 'cash' } })
  fireEvent.click(screen.getByRole('button', { name: i18n.t('payments.save') }))
  await waitFor(() => expect(api).toHaveBeenCalled())
  return api.mock.calls[0] as [string, { method: string; body: Record<string, string>; idempotencyKey: string }]
}

describe('PaymentSheet', () => {
  beforeEach(async () => { api.mockReset(); api.mockResolvedValue({}); await i18n.changeLanguage('en') })
  afterEach(cleanup)

  it('posts to the booking ledger and prefills what is left', async () => {
    const [path, opts] = await record('/equipment/bookings/b1/payments/', '33.34')
    expect(path).toBe('/equipment/bookings/b1/payments/')
    expect(opts.method).toBe('POST')
    expect(opts.body).toMatchObject({ amount: '33.34', method: 'cash' })
    expect(opts.idempotencyKey).toBeTruthy()
  })

  it('posts to the order ledger the same way', async () => {
    const [path, opts] = await record('/market/orders/o1/payments/', '100.00')
    expect(path).toBe('/market/orders/o1/payments/')
    expect(opts.body).toMatchObject({ amount: '100.00', method: 'cash' })
  })
})
