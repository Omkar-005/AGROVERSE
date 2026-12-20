// @vitest-environment jsdom
/** D-14: sign-out and a 401 redirect wipe the remembered username, so a shared phone shows an empty form. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, LOGIN_DRAFT_KEY, tokenStore } from '../../lib/api'
import { AuthProvider, useAuth } from '../../lib/auth'
import i18n from '../../lib/i18n'
import { LoginPage } from './LoginPage'

const mount = (ui: React.ReactElement) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><AuthProvider>{ui}</AuthProvider></MemoryRouter>
    </QueryClientProvider>,
  )
const field = () => screen.getByLabelText(i18n.t('auth.username')) as HTMLInputElement
function SignOutButton() {
  const { signOut } = useAuth()
  return <button onClick={signOut}>out</button>
}

beforeEach(async () => {
  localStorage.clear()
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'no' }), { status: 401 })))
  await i18n.changeLanguage('en')
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('shared phone: the sign-in form forgets the username', () => {
  it('sign out clears it, and the next sign-in form is empty', () => {
    tokenStore.set({ access: 'a', refresh: 'r' })
    const first = mount(<><LoginPage /><SignOutButton /></>)
    fireEvent.change(field(), { target: { value: 'asha_k' } })
    // presence first: the draft really was written, so "gone" below means something
    expect(localStorage.getItem(LOGIN_DRAFT_KEY)).toContain('asha_k')
    fireEvent.click(screen.getByText('out'))
    expect(localStorage.getItem(LOGIN_DRAFT_KEY)).toBeNull()
    expect(tokenStore.get()).toBeNull()
    first.unmount()
    mount(<LoginPage />)
    expect(field().value).toBe('')
  })

  it('a 401 that ends the session clears it too', async () => {
    tokenStore.set({ access: 'a', refresh: 'r' })
    localStorage.setItem(LOGIN_DRAFT_KEY, JSON.stringify({ username: 'asha_k' }))
    expect(localStorage.getItem(LOGIN_DRAFT_KEY)).toContain('asha_k') // presence first
    await expect(api('/auth/me/')).rejects.toBeTruthy()
    await waitFor(() => expect(tokenStore.get()).toBeNull())
    expect(localStorage.getItem(LOGIN_DRAFT_KEY)).toBeNull()
  })

  it('typing the username while signed out still keeps it for the visit', () => {
    const view = mount(<LoginPage />)
    fireEvent.change(field(), { target: { value: 'ravi' } })
    view.unmount()
    mount(<LoginPage />)
    expect(field().value).toBe('ravi')
  })
})
