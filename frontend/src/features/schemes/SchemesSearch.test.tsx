// @vitest-environment jsdom
/**
 * The Schemes page is the one place for schemes: a search box over every scheme, one flat list,
 * one step to answer the questions. Home and Profile no longer carry a schemes panel.
 * Presence before absence: each "not there" check first asserts the screen rendered real content.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { SchemesPage } from './SchemesPage'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ api }))

const scheme = (code: string, authority = 'Govt') => ({
  id: code, code, name_i18n_key: `schemes.names.${code}`, summary_i18n_key: `schemes.summaries.${code}`,
  authority, benefit_value_rs: null, benefit_period_i18n_key: '',
})
const ev = (code: string, summary: string, extra = {}) => ({
  scheme: scheme(code), summary, summary_i18n_key: `schemes.summary.${summary}`, group: 'x',
  warning_i18n_keys: [], needs_questions: [], needs_profile_fields: [], results: [], ...extra,
})
const q = (code: string) => ({
  code, i18n_key: `schemes.questions.${code}`, help_i18n_key: `schemes.questions.${code}_help`,
  answers: ['yes', 'no'], source_clause: 'x', family_scoped: false, step: 'land', tags: [],
  used_by: [], answer: null, declared_at: null,
})

// Deliberately in the wrong order: the page must sort likely first and ruled out last.
const ROWS = [
  ev('pmksy_pdmc', 'not_eligible'),
  ev('pmfby', 'more_info_needed', { needs_questions: ['ekyc_done', 'family_nri'] }),
  ev('pm_kisan', 'likely_eligible_self_declared'),
  ev('smam', 'more_info_needed', { needs_questions: ['ekyc_done'] }),
]

function mount() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><ToastProvider><SchemesPage /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}
const names = () => screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)

beforeEach(async () => {
  localStorage.clear()
  api.mockReset()
  api.mockImplementation(async (url: string) => {
    if (url.startsWith('/schemes/eligibility')) {
      return { schemes: ROWS, coverage: { count: 4, states: [], last_updated: null, directory_url: 'https://example.org' }, newly_eligible: [] }
    }
    if (url.startsWith('/schemes/questions')) return { questions: [q('ekyc_done'), q('family_nri')] }
    return {}
  })
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('Schemes page', () => {
  it('lists every scheme in one flat list, most useful first, with no group headings', async () => {
    mount()
    await screen.findByText(i18n.t('schemes.names.pm_kisan'))
    expect(names()).toEqual([
      i18n.t('schemes.names.pm_kisan'), i18n.t('schemes.names.pmfby'),
      i18n.t('schemes.names.smam'), i18n.t('schemes.names.pmksy_pdmc'),
    ])
    expect(screen.queryByText(/ruled out|not eligible \(/i)).toBeNull()
  })

  it('searches by name in the language on screen and says how many match', async () => {
    mount()
    await screen.findByText(i18n.t('schemes.names.pm_kisan'))
    fireEvent.change(screen.getByLabelText(i18n.t('schemes.search.label')), { target: { value: 'insurance' } })
    await waitFor(() => expect(names()).toEqual([i18n.t('schemes.names.pmfby')]))
    expect(screen.getByRole('status').textContent).toBe(i18n.t('schemes.search.count', { count: 1 }))
  })

  it('searches the one-line summary too, and is not case sensitive', async () => {
    mount()
    await screen.findByText(i18n.t('schemes.names.pm_kisan'))
    const word = i18n.t('schemes.summaries.smam').split(' ').find((w) => w.length > 6)!
    fireEvent.change(screen.getByLabelText(i18n.t('schemes.search.label')), { target: { value: word.toUpperCase() } })
    await waitFor(() => expect(names().length).toBeGreaterThan(0))
    expect(names()).toContain(i18n.t('schemes.names.smam'))
  })

  it('says so, plainly, when nothing matches, and the list comes back when cleared', async () => {
    mount()
    await screen.findByText(i18n.t('schemes.names.pm_kisan')) // presence first
    const box = screen.getByLabelText(i18n.t('schemes.search.label'))
    fireEvent.change(box, { target: { value: 'zzzzqq' } })
    expect(await screen.findByText(i18n.t('schemes.search.none', { q: 'zzzzqq' }))).toBeTruthy()
    expect(screen.queryAllByRole('heading', { level: 3 })).toHaveLength(0)
    fireEvent.change(box, { target: { value: '' } })
    await waitFor(() => expect(names()).toHaveLength(4))
  })

  it('offers one step to answer the questions, counts each question once, and opens them', async () => {
    mount()
    const card = (await screen.findByText(i18n.t('schemes.ask.title'))).closest('div')!
    // ekyc_done is needed by two schemes but is one question: 2 distinct, not 3
    expect(card.textContent).toContain(i18n.t('schemes.ask.body', { count: 2 }))
    fireEvent.click(within(card).getByRole('button', { name: i18n.t('schemes.ask.button') }))
    expect(await screen.findByText(i18n.t('schemes.questionsTitle'))).toBeTruthy()
  })

  it('says the agency decides when there is nothing the farmer can answer', async () => {
    api.mockImplementation(async (url: string) =>
      url.startsWith('/schemes/eligibility')
        ? { schemes: [ev('pm_kusum', 'more_info_needed'), ev('pmfby', 'more_info_needed', { needs_questions: ['ekyc_done'] })], coverage: { count: 2, states: [], last_updated: null, directory_url: 'x' }, newly_eligible: [] }
        : { questions: [q('ekyc_done')] })
    mount()
    await screen.findByText(i18n.t('schemes.names.pm_kusum')) // presence first
    const kusum = screen.getByText(i18n.t('schemes.names.pm_kusum')).closest('li')!
    const pmfby = screen.getByText(i18n.t('schemes.names.pmfby')).closest('li')!
    expect(kusum.textContent).toContain(i18n.t('schemes.summary.depends_on_authority'))
    expect(kusum.textContent).not.toContain(i18n.t('schemes.summary.more_info_needed'))
    expect(pmfby.textContent).toContain(i18n.t('schemes.summary.more_info_needed')) // answerable stays as it was
  })

  it('does not offer the questions when everything is answered', async () => {
    api.mockImplementation(async (url: string) =>
      url.startsWith('/schemes/eligibility')
        ? { schemes: [ev('pm_kisan', 'likely_eligible_self_declared')], coverage: { count: 1, states: [], last_updated: null, directory_url: 'x' }, newly_eligible: [] }
        : { questions: [] })
    mount()
    await screen.findByText(i18n.t('schemes.names.pm_kisan')) // presence first
    expect(screen.queryByText(i18n.t('schemes.ask.title'))).toBeNull()
  })

  it('renders in Marathi with no raw keys', async () => {
    await i18n.changeLanguage('mr')
    const { container } = mount()
    await screen.findByLabelText(i18n.t('schemes.search.label'))
    await waitFor(() => expect(container.textContent!.length).toBeGreaterThan(200))
    expect(container.textContent).toContain(i18n.t('schemes.ask.title'))
    expect(container.textContent).not.toMatch(/\b(schemes|profile)\.[a-zA-Z_]+\.[a-zA-Z_]+/)
  })
})
