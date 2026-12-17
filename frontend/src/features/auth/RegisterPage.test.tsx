// @vitest-environment jsdom
/** The "I am a" selector on the create-account screen: choosing a role must reach the API. */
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

describe('Register: role selector', () => {
  beforeEach(async () => {
    api.mockReset()
    api.mockImplementation((path: string) =>
      Promise.resolve(path === '/roles/' ? ROLES : path === '/auth/otp/request/' ? {} : { access: 'a', refresh: 'r', user: { preferred_language: 'en' } }))
    await i18n.changeLanguage('en')
  })
  afterEach(cleanup)

  it('offers every role and sends the chosen one', async () => {
    page()
    const select = (await screen.findByLabelText(i18n.t('auth.role'))) as HTMLSelectElement
    await waitFor(() => expect(select.options.length).toBe(3)) // presence first
    fireEvent.change(select, { target: { value: 'machinery_provider' } })
    expect(select.value).toBe('machinery_provider')
    fireEvent.change(screen.getByLabelText(i18n.t('auth.name')), { target: { value: 'Ravi' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'Ravi_K' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.confirmPin')), { target: { value: '482915' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.phone')), { target: { value: '9876543210' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.sendCode') }))
    const code = await screen.findByLabelText(i18n.t('auth.code'))
    expect((screen.getByLabelText(i18n.t('auth.role')) as HTMLSelectElement).value).toBe('machinery_provider')
    fireEvent.change(code, { target: { value: '123456' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.verifyRegister') }))
    await waitFor(() => expect(api).toHaveBeenCalledWith('/auth/register/', expect.anything()))
    const call = api.mock.calls.find((c) => c[0] === '/auth/register/')!
    expect(call[1].body.role).toBe('machinery_provider')
    expect(call[1].body.username).toBe('ravi_k') // lower-cased before it is sent
    expect(call[1].body.pin).toBe('482915')
    expect('confirmPin' in call[1].body).toBe(false)
  })

  it('says so, and can retry, when the roles cannot be loaded (e.g. a blocked host)', async () => {
    let fail = true
    api.mockImplementation((path: string) =>
      path === '/roles/' ? (fail ? Promise.reject(new ApiError(400, { detail: 'Bad host' })) : Promise.resolve(ROLES)) : Promise.resolve({}))
    page()
    const select = (await screen.findByLabelText(i18n.t('auth.role'))) as HTMLSelectElement
    expect(screen.getByLabelText(i18n.t('auth.name'))).toBeTruthy() // presence: the form rendered
    const alert = await screen.findByText(i18n.t('auth.rolesLoadFailed'))
    expect(alert).toBeTruthy()
    expect(select.options.length).toBe(0)
    expect(select.disabled).toBe(true)
    fail = false
    fireEvent.click(screen.getByRole('button', { name: i18n.t('common.retry') }))
    await waitFor(() => expect(select.options.length).toBe(3))
    expect(select.disabled).toBe(false)
    expect(screen.queryByText(i18n.t('auth.rolesLoadFailed'))).toBeNull()
  })

  it('asks for a register-purpose code, and on phone_registered shows the message and a sign-in link', async () => {
    api.mockImplementation((path: string) =>
      path === '/roles/' ? Promise.resolve(ROLES)
        : path === '/auth/otp/request/' ? Promise.reject(new ApiError(409, { detail: 'x', code: 'phone_registered' }))
          : Promise.resolve({}))
    page()
    await waitFor(() => expect((screen.getByLabelText(i18n.t('auth.role')) as HTMLSelectElement).options.length).toBe(3))
    fireEvent.change(screen.getByLabelText(i18n.t('auth.name')), { target: { value: 'Ravi' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.username')), { target: { value: 'Ravi_K' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.pin')), { target: { value: '482915' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.confirmPin')), { target: { value: '482915' } })
    fireEvent.change(screen.getByLabelText(i18n.t('auth.phone')), { target: { value: '9876543210' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('auth.sendCode') }))
    expect(await screen.findByText(i18n.t('apiErrors.phone_registered'))).toBeTruthy()
    const links = screen.getAllByRole('link', { name: i18n.t('auth.goLogin') })
    expect(links.length).toBe(2) // the new button and the footer link
    links.forEach((l) => expect(l.getAttribute('href')).toBe('/login'))
    const sent = api.mock.calls.find((c) => c[0] === '/auth/otp/request/')!
    expect(sent[1].body).toEqual({ phone: '9876543210', purpose: 'register' })
    expect(screen.queryByLabelText(i18n.t('auth.code'))).toBeNull() // no code step was opened
  })
})
