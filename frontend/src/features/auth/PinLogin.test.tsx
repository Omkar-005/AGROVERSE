// @vitest-environment jsdom
/** Sign-in shows a username and a PIN and never a phone number or a code. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import i18n from '../../lib/i18n'
import { ApiError } from '../../lib/api'
import { AuthProvider } from '../../lib/auth'
import { LoginPage } from './LoginPage'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api }))

/** The sign-in screen also asks for the demo list; these are only the sign-in calls. */
const loginCalls = () => api.mock.calls.filter((c) => c[0] === '/auth/pin-login/')

function mount(ui: React.ReactElement) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter><AuthProvider>{ui}</AuthProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

const DEMO = {
  pin: '135792',
  accounts: [
    { username: 'demo_farmer_1', role: 'farmer', name: 'Demo Farmer 001' },
    { username: 'demo_buyer_1', role: 'agri_buyer', name: 'Demo Agri Buyer 1' },
    { username: 'demo_industry_1', role: 'industrial_buyer', name: 'Demo Industrial Buyer 1' },
  ],
}

describe('Demo account picker', () => {
  beforeEach(async () => { api.mockReset(); localStorage.clear(); await i18n.changeLanguage('en') })
  afterEach(cleanup)

  it('is absent when the server has demo sign-in switched off', async () => {
    api.mockImplementation(async () => { throw new ApiError(404, { detail: 'Not found.' }) })
    mount(<LoginPage />)
    await waitFor(() => expect(api.mock.calls.some((c) => c[0] === '/auth/demo-accounts/')).toBe(true)) // asked first
    expect(screen.getByLabelText(i18n.t('auth.username'))).toBeTruthy()
    expect(screen.queryByLabelText(i18n.t('auth.demoPick'))).toBeNull()
  })

  it('lists usable roles, hides roles with no screens, and fills username and PIN', async () => {
    api.mockResolvedValue(DEMO)
    mount(<LoginPage />)
    const select = (await screen.findByLabelText(i18n.t('auth.demoPick'))) as HTMLSelectElement
    const labels = [...select.options].map((o) => o.textContent)
    expect(labels).toContain('Farmer: Demo Farmer 001') // presence first
    expect(labels).toContain('Agricultural buyer: Demo Agri Buyer 1')
    expect(labels.some((l) => /Industrial/.test(l ?? ''))).toBe(false)
    fireEvent.change(select, { target: { value: 'demo_buyer_1' } })
    await waitFor(() => expect((screen.getByLabelText(i18n.t('auth.username')) as HTMLInputElement).value).toBe('demo_buyer_1'))
    expect((screen.getByLabelText(i18n.t('auth.pin')) as HTMLInputElement).value).toBe('135792')
    expect(loginCalls()).toHaveLength(0) // nothing is submitted until the person presses Sign in
  })
})

describe('Demo picker label says it is for evaluation', () => {
  beforeEach(() => { api.mockReset(); localStorage.clear() })
  afterEach(cleanup)

  const EXACT: Record<string, string> = {
    en: 'Try a demo account (Just for evaluation)',
    mr: 'डेमो खाते वापरून पहा (फक्त मूल्यमापनासाठी)',
    hi: 'डेमो खाता आज़माएँ (केवल मूल्यांकन के लिए)',
  }

  for (const lng of ['en', 'mr', 'hi']) {
    it(`reads the full label in ${lng}`, async () => {
      await i18n.changeLanguage(lng)
      api.mockResolvedValue(DEMO)
      mount(<LoginPage />)
      const select = (await screen.findByLabelText(new RegExp(EXACT[lng].replace(/[()]/g, '\\$&')))) as HTMLSelectElement
      expect(select.id).toBe('demo-account') // presence first: the control was found
      const label = document.querySelector('label[for="demo-account"]')
      expect(label?.textContent ?? '').toContain(EXACT[lng]) // then the exact text, suffix included
    })
  }
})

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
    expect(screen.queryByLabelText(/mobile|phone|code/i)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.showPin') }))
    expect(pin.type).toBe('text')
  })

  it('posts the lower-cased username and PIN, and never stores the PIN', async () => {
    api.mockResolvedValue({ access: 'a', refresh: 'r', user: { preferred_language: 'en', username: 'asha_k' } })
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'Asha_K' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    await waitFor(() => expect(loginCalls().length).toBeGreaterThan(0))
    const [path, opts] = loginCalls()[0]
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
    await waitFor(() => expect(loginCalls().length).toBeGreaterThan(0))
    expect(loginCalls()[0][1].body.username).toBe('राजू patil')
    cleanup()
    api.mockClear()
    localStorage.clear() // the first username was kept as a draft
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    expect(await screen.findByText(i18n.t('validation.username'))).toBeTruthy()
    expect(loginCalls()).toHaveLength(0)
  })

  it('rejects a short PIN before calling the server', async () => {
    mount(<LoginPage />)
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'asha_k' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '1234' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.signInButton') }))
    expect(await screen.findByText(i18n.t('validation.pin'))).toBeTruthy()
    expect(loginCalls()).toHaveLength(0)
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

  it('says who resets a forgotten PIN, and there is no code or phone route', () => {
    mount(<LoginPage />)
    expect(screen.getByText(i18n.t('auth.forgotPinHelp'))).toBeTruthy()
    expect(screen.queryByRole('link', { name: /forgot-pin/i })).toBeNull()
    expect(screen.queryByLabelText(i18n.t('auth.username'))).toBeTruthy() // presence first
  })
})
