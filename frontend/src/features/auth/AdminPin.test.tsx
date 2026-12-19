// @vitest-environment jsdom
/** Forced PIN change after an admin reset, and the admin screen that issues the temporary PIN. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import i18n from '../../lib/i18n'
import { ApiError } from '../../lib/api'
import { AuthProvider } from '../../lib/auth'
import { PinResetPage } from '../admin/PinResetPage'
import { ChangePinPage } from './ChangePinPage'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api }))

function mount(ui: React.ReactElement) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter><AuthProvider>{ui}</AuthProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Admin PIN reset', () => {
  beforeEach(async () => {
    api.mockReset()
    await i18n.changeLanguage('en')
  })
  afterEach(cleanup)

  it('sends the lower-cased username and shows the temporary PIN once', async () => {
    api.mockResolvedValue({ username: 'asha_k', temporary_pin: '739051' })
    mount(<PinResetPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: ' Asha_K ' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('admin.resetButton') }))
    const pin = await screen.findByTestId('temporary-pin')
    expect(pin.textContent).toBe('739051')
    expect(api).toHaveBeenCalledWith('/auth/reset-pin/', { method: 'POST', body: { username: 'asha_k' } })
    // the PIN is not written to storage
    const stored = Object.keys(localStorage).map((k) => localStorage.getItem(k) ?? '').join('|')
    expect(stored).not.toContain('739051')
  })

  it('shows the not-found message and no PIN', async () => {
    api.mockRejectedValue(new ApiError(404, { detail: 'x', code: 'user_not_found' }))
    mount(<PinResetPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'nobody' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('admin.resetButton') }))
    expect(await screen.findByText(i18n.t('apiErrors.user_not_found'))).toBeTruthy()
    expect(screen.queryByTestId('temporary-pin')).toBeNull()
  })
})

describe('Change PIN', () => {
  beforeEach(async () => {
    api.mockReset()
    await i18n.changeLanguage('en')
  })
  afterEach(cleanup)

  it('asks for the new PIN twice and posts only the PIN', async () => {
    api.mockImplementation((path: string) =>
      Promise.resolve(
        path === '/auth/me/' ? { role: 'farmer', must_change_pin: true, preferred_language: 'en' }
        // the real endpoint answers with the full, updated user
        : path === '/auth/change-pin/' ? { role: 'farmer', must_change_pin: false, preferred_language: 'en' }
        : {}))
    localStorage.setItem('agroverse.tokens', JSON.stringify({ access: 'a', refresh: 'r' }))
    mount(<ChangePinPage />)
    expect(screen.getByLabelText(i18n.t('auth.newPin'))).toBeTruthy() // presence first
    fireEvent.change(screen.getByLabelText(i18n.t('auth.newPin')), { target: { value: '906417' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.confirmPin')), { target: { value: '906417' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.savePin') }))
    await waitFor(() => expect(api.mock.calls.some((c) => c[0] === '/auth/change-pin/')).toBe(true))
    const call = api.mock.calls.find((c) => c[0] === '/auth/change-pin/')!
    expect(call[1].body).toEqual({ pin: '906417' })
    expect(call[1].idempotencyKey).toBeTruthy()
  })
})
