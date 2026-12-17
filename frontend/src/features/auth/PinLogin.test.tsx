// @vitest-environment jsdom
/** Daily sign-in shows a username and a PIN and never a phone number. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import i18n from '../../lib/i18n'
import { ApiError } from '../../lib/api'
import { AuthProvider } from '../../lib/auth'
import { LoginPage } from './LoginPage'
import { ForgotPinPage } from './ForgotPinPage'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api }))

function mount(ui: React.ReactElement) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter><AuthProvider>{ui}</AuthProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Sign in with username and PIN', () => {
  beforeEach(async () => {
    api.mockReset()
    localStorage.clear()
    await i18n.changeLanguage('en')
  })
  afterEach(cleanup)

  it('has no phone field, masks the PIN and uses a numeric keypad', () => {
    mount(<LoginPage />)
    expect(screen.getByLabelText(i18n.t('auth.username'))).toBeTruthy() // presence first
    const pin = screen.getByLabelText(i18n.t('auth.pin')) as HTMLInputElement
    expect(pin.type).toBe('password')
    expect(pin.inputMode).toBe('numeric')
    expect(pin.maxLength).toBe(6)
    expect(screen.queryByLabelText(i18n.t('auth.phone'))).toBeNull()
    expect(screen.queryByLabelText(i18n.t('auth.code'))).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.showPin') }))
    expect(pin.type).toBe('text')
  })

  it('posts the lower-cased username and PIN, and never stores the PIN', async () => {
    api.mockResolvedValue({ access: 'a', refresh: 'r', user: { preferred_language: 'en', username: 'asha_k' } })
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'Asha_K' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    await waitFor(() => expect(api).toHaveBeenCalled())
    const [path, opts] = api.mock.calls[0]
    expect(path).toBe('/auth/pin-login/')
    expect(opts.body).toEqual({ username: 'asha_k', pin: '482915' })
    const stored = Object.keys(localStorage).map((k) => localStorage.getItem(k) ?? '').join('|')
    expect(stored).toContain('Asha_K') // the username draft is kept (presence)
    expect(stored).not.toContain('482915')
  })

  it('accepts any username text, including spaces and Marathi, and only refuses an empty one', async () => {
    api.mockResolvedValue({ access: 'a', refresh: 'r', user: { preferred_language: 'en', username: 'x' } })
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: '  राजू   Patil ' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    await waitFor(() => expect(api).toHaveBeenCalled())
    expect(api.mock.calls[0][1].body.username).toBe('राजू patil')
    cleanup()
    api.mockClear()
    localStorage.clear() // the first username was kept as a draft
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    expect(await screen.findByText(i18n.t('validation.username'))).toBeTruthy()
    expect(api).not.toHaveBeenCalled()
  })

  it('rejects a short PIN before calling the server', async () => {
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'asha_k' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '1234' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    expect(await screen.findByText(i18n.t('validation.pin'))).toBeTruthy()
    expect(api).not.toHaveBeenCalled()
  })

  it('shows the lock message with the minutes', async () => {
    api.mockRejectedValue(new ApiError(429, { detail: 'x', code: 'account_locked', params: { minutes: '15' } }))
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'asha_k' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    expect(await screen.findByText(i18n.t('apiErrors.account_locked', { minutes: '15' }))).toBeTruthy()
    expect(i18n.t('apiErrors.account_locked', { minutes: '15' })).toContain('15')
  })

  it('links to the forgot-PIN screen, which asks for the phone only there', async () => {
    mount(<LoginPage />)
    const link = screen.getByRole('link', { name: i18n.t('auth.forgotPin') })
    expect(link.getAttribute('href')).toBe('/forgot-pin')
    cleanup()
    api.mockResolvedValue({})
    mount(<ForgotPinPage />)
    expect(screen.getByLabelText(i18n.t('auth.phone'))).toBeTruthy()
  })
})
