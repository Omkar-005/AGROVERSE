// @vitest-environment jsdom
/** The optional contact phone on the farmer profile: numeric keypad, validated, hint in 3 languages. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import i18n from '../../lib/i18n'
import { ProfilePage } from './ProfilePage'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api }))

const PROFILE = {
  id: 'f1', name: 'Asha', phone: '', contact_phone: '', village: 'Pangri', district: 'Nashik',
  land_area: null, land_area_unit: null, operational_area: null, operational_area_unit: null, is_demo_data: false,
}
const patches = () => api.mock.calls.filter((c) => c[1]?.method === 'PATCH')
const mount = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter><ProfilePage /></MemoryRouter>
    </QueryClientProvider>,
  )

beforeEach(async () => {
  api.mockReset()
  api.mockImplementation(async (path: string, opts?: { method?: string; body?: Record<string, unknown> }) => {
    if (path === '/units/') return []
    if (opts?.method === 'PATCH') return { ...PROFILE, ...opts.body }
    return PROFILE
  })
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('contact phone on the profile', () => {
  it('is a phone keypad input and sends the number as typed for the server to normalise', async () => {
    mount()
    const input = (await screen.findByLabelText(i18n.t('profile.contactPhone'))) as HTMLInputElement
    expect(input.type).toBe('tel')
    expect(input.inputMode).toBe('tel')
    fireEvent.change(input, { target: { value: '+91 98765 43210' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('common.save') }))
    await waitFor(() => expect(patches().length).toBe(1))
    expect(patches()[0][1].body.contact_phone).toBe('+91 98765 43210')
  })

  it('refuses a number that is not a 10 digit Indian mobile, before calling the server', async () => {
    mount()
    const input = await screen.findByLabelText(i18n.t('profile.contactPhone'))
    fireEvent.change(input, { target: { value: '12345' } })
    fireEvent.click(screen.getByRole('button', { name: i18n.t('common.save') }))
    expect(await screen.findByText(i18n.t('validation.phone'))).toBeTruthy()
    expect(patches()).toHaveLength(0)
  })

  it('may be left empty', async () => {
    mount()
    await screen.findByLabelText(i18n.t('profile.contactPhone'))
    fireEvent.click(screen.getByRole('button', { name: i18n.t('common.save') }))
    await waitFor(() => expect(patches().length).toBe(1))
    expect(patches()[0][1].body.contact_phone).toBe('')
  })

  it.each(['en', 'mr', 'hi'])('shows the bank-linked hint next to the field in %s, no raw keys', async (lng) => {
    await i18n.changeLanguage(lng)
    mount()
    await screen.findByLabelText(i18n.t('profile.contactPhone')) // presence first
    expect(screen.getByText(i18n.t('profile.contactPhoneHint'))).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/\b(profile|validation|common)\.[A-Za-z]+/)
    expect(JSON.stringify(document.body.textContent)).not.toContain('UPI ID') // no financial detail asked
  })
})
