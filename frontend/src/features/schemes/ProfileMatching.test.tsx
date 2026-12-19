// @vitest-environment jsdom
/**
 * The profile scheme questions and the "Schemes for you" panel. Presence before absence: each
 * "nothing wrong on screen" check first asserts the screen rendered real content.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { ProfileSchemeQuestions } from './ProfileSchemeQuestions'
import { SchemesForYou } from './SchemesForYou'

const api = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ api }))

const q = (code: string, step: string, extra = {}) => ({
  code, i18n_key: `schemes.questions.${code}`, help_i18n_key: `schemes.questions.${code}_help`,
  answers: ['yes', 'no'], source_clause: 'x', family_scoped: false, step, tags: [],
  used_by: [{ code: 'pm_kisan', name_i18n_key: 'schemes.names.pm_kisan' }],
  answer: null, declared_at: null, ...extra,
})
const QUESTIONS = [
  q('institutional_holder', 'land'), q('family_income_tax', 'family'), q('ekyc_done', 'papers'),
]

const rule = (o: Record<string, unknown>) => ({
  rule_code: 'declaration', outcome: 'unknown', message_i18n_key: 'schemes.rules.question_missing',
  params: {}, source_clause: '', needs_question: null, needs_profile_field: null,
  remediable: false, self_declared: false, declared_at: null, gap: null, ...o,
})
const scheme = (code: string) => ({ code, name_i18n_key: `schemes.names.${code}` })
const ev = (code: string, group: string, summary: string, extra = {}) => ({
  scheme: scheme(code), summary, summary_i18n_key: `schemes.summary.${summary}`, group,
  warning_i18n_keys: [], needs_questions: [], needs_profile_fields: [], results: [], ...extra,
})

function mount(ui: React.ReactElement) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><ToastProvider>{ui}</ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(async () => {
  localStorage.clear()
  api.mockReset()
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('ProfileSchemeQuestions', () => {
  beforeEach(() => {
    api.mockImplementation(async (url: string) => {
      if (url.startsWith('/schemes/questions')) return { questions: QUESTIONS }
      if (url.startsWith('/farms')) return { count: 2, results: [] }
      return {}
    })
  })

  it('asks one step at a time, says why, and offers "I don\'t know" on every question', async () => {
    mount(<ProfileSchemeQuestions />)
    expect(await screen.findByTestId('why-institutional_holder')).toBeTruthy()
    expect(screen.queryByText(i18n.t('schemes.questions.family_income_tax'))).toBeNull()
    const radios = screen.getAllByRole('radio')
    expect(radios.length).toBe(3) // yes, no, don't know: presence before the absence check below
    expect(screen.getByText(i18n.t('schemes.dontKnow'))).toBeTruthy()
    expect(screen.getByTestId('farm-count').textContent).toContain('2')
    expect(document.body.textContent).not.toMatch(/schemes\.\w+\.\w+/) // no raw keys

    fireEvent.click(screen.getByRole('button', { name: new RegExp(i18n.t('profile.schemeQ.steps.family')) }))
    expect(await screen.findByText(i18n.t('schemes.questions.family_income_tax'))).toBeTruthy()
  })

  it('does not pre-fill, saves only what was touched, and sends "unknown" for I don\'t know', async () => {
    mount(<ProfileSchemeQuestions />)
    await screen.findByTestId('why-institutional_holder')
    expect((screen.getAllByRole('radio') as HTMLInputElement[]).some((r) => r.checked)).toBe(false)
    const save = screen.getByRole('button', { name: i18n.t('profile.schemeQ.save') }) as HTMLButtonElement
    expect(save.disabled).toBe(true)

    fireEvent.click(screen.getByLabelText(i18n.t('schemes.dontKnow')))
    expect(save.disabled).toBe(false)
    fireEvent.click(save)
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        '/schemes/declarations/',
        expect.objectContaining({ method: 'POST', body: { answers: { institutional_holder: 'unknown' } } }),
      ),
    )
  })

  it('keeps a half-answered draft across a remount', async () => {
    const first = mount(<ProfileSchemeQuestions />)
    await screen.findByTestId('why-institutional_holder')
    fireEvent.click(screen.getByLabelText(i18n.t('schemes.no')))
    first.unmount()
    mount(<ProfileSchemeQuestions />)
    await screen.findByTestId('why-institutional_holder')
    expect((screen.getByLabelText(i18n.t('schemes.no')) as HTMLInputElement).checked).toBe(true)
  })
})

describe('SchemesForYou', () => {
  const rows = [
    ev('pm_kisan', 'potentially_eligible', 'likely_eligible_self_declared'),
    ev('pmfby', 'more_info_required', 'more_info_needed', { needs_questions: ['ekyc_done', 'family_nri'] }),
    ev('pmksy_pdmc', 'not_eligible', 'not_eligible', {
      results: [rule({ outcome: 'fail', message_i18n_key: 'schemes.rules.operational_area_below_fail', params: { threshold_ha: '5.0', area_ha: '8' } })],
    }),
  ]
  beforeEach(() => {
    api.mockImplementation(async (url: string) => {
      if (url.startsWith('/schemes/eligibility')) return { schemes: rows }
      if (url.startsWith('/schemes/questions')) return { questions: QUESTIONS }
      return {}
    })
  })

  it('shows likely, undecided and ruled-out schemes with counts from the query', async () => {
    mount(<SchemesForYou />)
    const panel = await screen.findByTestId('schemes-for-you')
    await waitFor(() => expect(panel.querySelectorAll('section').length).toBe(3))
    expect(panel.textContent).toContain(i18n.t('schemes.forYou.likely', { count: 1 }))
    expect(panel.textContent).toContain(i18n.t('schemes.forYou.ruledOut', { count: 1 }))
    expect(panel.textContent).toContain(i18n.t('schemes.warning.self_declared_recovery'))
    expect(panel.textContent).toContain(i18n.t('schemes.forYou.moreQuestions', { count: 1 }))
  })

  it('names the exact missing question and opens it on tap', async () => {
    mount(<SchemesForYou />)
    await screen.findByTestId('schemes-for-you')
    expect(await screen.findByText(i18n.t('schemes.forYou.missing', { question: i18n.t('schemes.questions.ekyc_done') }))).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: i18n.t('schemes.forYou.answerNow') }))
    expect(await screen.findByText(i18n.t('schemes.questionsTitle'))).toBeTruthy()
  })

  it('renders nothing misleading when there are no schemes', async () => {
    api.mockImplementation(async () => ({ schemes: [] }))
    mount(<SchemesForYou />)
    expect(await screen.findByText(i18n.t('schemes.forYou.none'))).toBeTruthy()
    expect(screen.queryByText(i18n.t('schemes.warning.self_declared_recovery'))).toBeNull()
  })

  it('renders in Marathi with no raw keys', async () => {
    await i18n.changeLanguage('mr')
    mount(<SchemesForYou />)
    const panel = await screen.findByTestId('schemes-for-you')
    await waitFor(() => expect(panel.textContent!.length).toBeGreaterThan(80))
    expect(panel.textContent).toContain(i18n.t('schemes.forYou.title'))
    expect(panel.textContent).not.toMatch(/\b(schemes|profile)\.[a-zA-Z_]+\.[a-zA-Z_]+/)
  })
})
