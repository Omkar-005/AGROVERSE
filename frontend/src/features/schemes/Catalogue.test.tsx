// @vitest-environment jsdom
/**
 * Information-only schemes on the Schemes page: a "May be relevant to you" section below the
 * rule-checked list, never a verdict, searched by the same box. Presence before absence: every
 * "not there" check first asserts the entries exist and the page rendered.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { SchemesPage } from './SchemesPage'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ api }))

const entry = (code: string, name: string, extra = {}) => ({
  id: code, code, name, department: 'Ministry of Agriculture & Farmers Welfare', level: 'central',
  benefit_text: `Benefit line for ${name}.`, tags: ['has_farm'],
  official_url: `https://pib.gov.in/PressReleasePage.aspx?PRID=${code}`,
  source_name: 'PIB release 1, 1 Jan 2025', source_read_on: '2026-12-20', ...extra,
})
const ENTRIES = [
  entry('kcc', 'Kisan Credit Card'),
  entry('aif', 'Agriculture Infrastructure Fund', { tags: ['storage'] }),
]
let suggested: string[] = ['kcc']

function mount() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><ToastProvider><SchemesPage /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(async () => {
  localStorage.clear()
  suggested = ['kcc']
  api.mockReset()
  api.mockImplementation(async (url: string) => {
    if (url.startsWith('/schemes/eligibility')) {
      return { schemes: [], coverage: { count: 0, states: [], last_updated: null, directory_url: 'https://example.org' }, newly_eligible: [] }
    }
    if (url.startsWith('/schemes/catalogue')) return { entries: ENTRIES, suggested }
    return { questions: [] }
  })
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

const LABEL = {
  en: 'May be relevant. Not checked by this app. Check the official portal.',
  mr: 'संबंधित असू शकते. या अ‍ॅपने तपासलेले नाही. अधिकृत पोर्टल पाहा.',
  hi: 'प्रासंगिक हो सकती है। इस ऐप ने जाँचा नहीं है। आधिकारिक पोर्टल देखें।',
} as const

describe('information-only catalogue', () => {
  for (const lang of ['en', 'mr', 'hi'] as const) {
    it(`labels every card, shows source and date, opens the official page, in ${lang}`, async () => {
      await i18n.changeLanguage(lang)
      mount()
      const card = (await screen.findByRole('heading', { level: 3, name: 'Kisan Credit Card' })).closest('li')!
      // presence first: a real card with real content
      expect(card.textContent!.length).toBeGreaterThan(80)
      expect(card.textContent).toContain(LABEL[lang])
      expect(card.textContent).toContain('PIB release 1, 1 Jan 2025')
      expect(card.textContent).toMatch(/2026|२०२६/)
      const link = card.querySelector('a')!
      expect(link.getAttribute('href')).toBe('https://pib.gov.in/PressReleasePage.aspx?PRID=kcc')
      expect(link.getAttribute('target')).toBe('_blank')
      expect(link.getAttribute('rel')).toContain('noopener')
      // no raw keys anywhere on the page, no verdict words in the label
      expect(document.body.textContent).not.toMatch(/schemes\.catalogue/)
      expect(card.textContent).not.toMatch(/\b(eligible|likely)\b/i)
      // translation note only off English
      const pending = card.textContent!.includes(i18n.t('schemes.catalogue.pending'))
      expect(pending).toBe(lang !== 'en')
    })
  }

  it('without a search shows only the entries that match the profile, below the list', async () => {
    mount()
    await screen.findByRole('heading', { level: 3, name: 'Kisan Credit Card' })
    expect(screen.getByRole('heading', { level: 2, name: 'May be relevant to you' })).toBeTruthy()
    expect(screen.queryByRole('heading', { level: 3, name: 'Agriculture Infrastructure Fund' })).toBeNull()
  })

  it('the search box finds a catalogue entry that is not suggested', async () => {
    mount()
    await screen.findByRole('heading', { level: 3, name: 'Kisan Credit Card' })
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'infrastructure' } })
    expect(await screen.findByRole('heading', { level: 3, name: 'Agriculture Infrastructure Fund' })).toBeTruthy()
    expect(screen.queryByRole('heading', { level: 3, name: 'Kisan Credit Card' })).toBeNull()
    expect(screen.getByRole('heading', { level: 2, name: /matching your search/ })).toBeTruthy()
  })

  it('shows no section when nothing matches the profile and nothing is searched', async () => {
    suggested = []
    mount()
    await waitFor(() => expect(api).toHaveBeenCalledWith('/schemes/catalogue/'))
    // the entries exist (search would find them); only the suggestion list is empty
    await waitFor(() => expect(screen.getByRole('searchbox')).toBeTruthy())
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByRole('heading', { level: 2, name: 'May be relevant to you' })).toBeNull()
    expect(screen.queryByRole('heading', { level: 3, name: 'Kisan Credit Card' })).toBeNull()
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'credit' } })
    expect(await screen.findByRole('heading', { level: 3, name: 'Kisan Credit Card' })).toBeTruthy()
  })
})
