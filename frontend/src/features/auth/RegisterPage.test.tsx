// @vitest-environment jsdom
/** Create account: name, role, username, PIN. No phone number and no code step. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import i18n from '../../lib/i18n'
import { ApiError } from '../../lib/api'
import { AuthProvider } from '../../lib/auth'
import { RegisterPage } from './RegisterPage'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api }))

const ROLES = [
  { code: 'farmer', name: 'Farmer' },
  { code: 'agri_buyer', name: 'Agricultural buyer' },
  { code: 'machinery_provider', name: 'Machinery provider' },
]

function page() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter><AuthProvider><RegisterPage /></AuthProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

function fill(username = 'Ravi_K', pin = '482915', confirm = pin) {
  fireEvent.change(screen.getByLabelText(i18n.t('auth.name')), { target: { value: 'Ravi' } })
  fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: username } })
  fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: pin } })
  fireEvent.change(screen.getByLabelText(i18n.t('auth.confirmPin')), { target: { value: confirm } })
}

describe('Register', () => {
  beforeEach(async () => {
    api.mockReset()
    localStorage.clear()
    api.mockImplementation((path: string) =>
      Promise.resolve(path === '/roles/' ? ROLES : { access: 'a', refresh: 'r', user: { preferred_language: 'en' } }))
    await i18n.changeLanguage('en')
  })
  afterEach(cleanup)

  it('has no phone or code field and sends the chosen role, username and PIN in one step', async () => {
    page()
    const select = (await screen.findByLabelText(i18n.t('auth.role'))) as HTMLSelectElement
    await waitFor(() => expect(select.options.length).toBe(3)) // presence first
    expect(screen.queryByLabelText(/mobile|phone|code/i)).toBeNull()
    fireEvent.change(select, { target: { value: 'machinery_provider' } })
    fill()
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.verifyRegister') }))
    await waitFor(() => expect(api).toHaveBeenCalledWith('/auth/register/', expect.anything()))
    const call = api.mock.calls.find((c) => c[0] === '/auth/register/')!
    expect(call[1].body).toEqual({ name: 'Ravi', role: 'machinery_provider', username: 'ravi_k', pin: '482915' })
    expect(api.mock.calls.some((c) => String(c[0]).includes('otp'))).toBe(false)
  })

  it('does not call the server when the two PINs differ, and keeps the PIN out of storage', async () => {
    page()
    await waitFor(() => expect((screen.getByLabelText(i18n.t('auth.role')) as HTMLSelectElement).options.length).toBe(3))
    fill('ravi_k', '482915', '482916')
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.verifyRegister') }))
    expect(await screen.findByText(i18n.t('validation.pinMatch'))).toBeTruthy()
    expect(api.mock.calls.some((c) => c[0] === '/auth/register/')).toBe(false)
    const stored = Object.keys(localStorage).map((k) => localStorage.getItem(k) ?? '').join('|')
    expect(stored).toContain('ravi_k') // the draft exists (presence)
    expect(stored).not.toContain('482915')
  })

  it('shows the taken-username message from the server', async () => {
    api.mockImplementation((path: string) =>
      path === '/roles/' ? Promise.resolve(ROLES)
        : Promise.reject(new ApiError(409, { detail: 'x', code: 'username_taken' })))
    page()
    await waitFor(() => expect((screen.getByLabelText(i18n.t('auth.role')) as HTMLSelectElement).options.length).toBe(3))
    fill()
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.verifyRegister') }))
    expect(await screen.findByText(i18n.t('apiErrors.username_taken'))).toBeTruthy()
  })

  it('says so, and can retry, when the roles cannot be loaded', async () => {
    let fail = true
    api.mockImplementation((path: string) =>
      path === '/roles/' ? (fail ? Promise.reject(new ApiError(400, { detail: 'Bad host' })) : Promise.resolve(ROLES)) : Promise.resolve({}))
    page()
    const select = (await screen.findByLabelText(i18n.t('auth.role'))) as HTMLSelectElement
    expect(screen.getByLabelText(i18n.t('auth.name'))).toBeTruthy() // presence: the form rendered
    expect(await screen.findByText(i18n.t('auth.rolesLoadFailed'))).toBeTruthy()
    expect(select.options.length).toBe(0)
    expect(select.disabled).toBe(true)
    fail = false
    fireEvent.click(screen.getByRole('button', { name: i18n.t('common.retry') }))
    await waitFor(() => expect(select.options.length).toBe(3))
    expect(select.disabled).toBe(false)
  })
})
