// @vitest-environment jsdom
/** The language picked on the sign-in screen survives sign-in; otherwise the account's language applies. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { AuthProvider, useAuth } from './auth'
import i18n from './i18n'
import type { AuthResponse } from './types'

const api = vi.hoisted(() => vi.fn())
vi.mock('./api', async (orig) => ({ ...(await orig<typeof import('./api')>()), api }))

const response = (lang: 'en' | 'hi' | 'mr'): AuthResponse =>
  ({ access: 'a', refresh: 'r', user: { id: 'u1', username: 'x', role: 'farmer', preferred_language: lang } }) as unknown as AuthResponse

function Harness({ account }: { account: AuthResponse }) {
  const { signIn, user } = useAuth()
  return (
    <div>
      <LanguageSwitcher />
      <button onClick={() => signIn(account)}>sign-in</button>
      <p data-testid="who">{user ? 'in' : 'out'}</p>
    </div>
  )
}
const mount = (account: AuthResponse) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AuthProvider><Harness account={account} /></AuthProvider>
    </QueryClientProvider>,
  )
const patches = () => api.mock.calls.filter((c) => c[1]?.method === 'PATCH')

beforeEach(async () => {
  api.mockReset(); localStorage.clear()
  api.mockImplementation(async (path: string, opts?: { method?: string; body?: { preferred_language: string } }) =>
    path === '/auth/me/' && opts?.method === 'PATCH'
      ? { ...response('en').user, preferred_language: opts.body!.preferred_language }
      : response('en').user)
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('language on the sign-in screen', () => {
  it('keeps the language tapped before signing in, and saves it to the account', async () => {
    mount(response('en')) // the account says English
    fireEvent.change(screen.getByLabelText(i18n.t('language.label')), { target: { value: 'mr' } })
    await waitFor(() => expect(i18n.language).toBe('mr'))
    expect(patches()).toHaveLength(0) // signed out: nothing to save to yet
    fireEvent.click(screen.getByText('sign-in'))
    await waitFor(() => expect(screen.getByTestId('who').textContent).toBe('in')) // signed in: presence first
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(i18n.language).toBe('mr') // not switched back to the account's English
    expect(patches()).toHaveLength(1)
    expect(patches()[0][1].body).toEqual({ preferred_language: 'mr' })
  })

  it('uses the account language when nothing was tapped, and saves nothing', async () => {
    mount(response('hi')) // the account says Hindi; the screen starts in English
    fireEvent.click(screen.getByText('sign-in'))
    await waitFor(() => expect(screen.getByTestId('who').textContent).toBe('in'))
    await waitFor(() => expect(i18n.language).toBe('hi')) // the account's language applied (presence)
    expect(patches()).toHaveLength(0)
  })

  it('does not save anything when the tapped language already is the account language', async () => {
    mount(response('mr'))
    fireEvent.change(screen.getByLabelText(i18n.t('language.label')), { target: { value: 'mr' } })
    await waitFor(() => expect(i18n.language).toBe('mr'))
    fireEvent.click(screen.getByText('sign-in'))
    await waitFor(() => expect(screen.getByTestId('who').textContent).toBe('in'))
    expect(i18n.language).toBe('mr')
    expect(patches()).toHaveLength(0)
  })
})
