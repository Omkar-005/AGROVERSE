import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { PageHeader } from '../../components/PageHeader'
import { Card } from '../../components/ui/Card'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { api } from '../../lib/api'
import { dateOnly } from '../../lib/format'
import { summaryTone } from './summary'
import { Button } from '../../components/ui/Button'
import { CatalogueSection } from './CatalogueSection'
import { DeclarationsSheet } from './DeclarationsSheet'
import type { CatalogueResponse, Coverage, Evaluation, NewlyEligible, RuleResult, Summary } from './types'

/** Most useful first: likely, then needs an action, then needs answers, ruled out last. */
const ORDER: Record<Summary, number> = {
  likely_eligible_self_declared: 0, action_needed: 1, more_info_needed: 2, not_eligible: 3,
}

/** Where a missing piece of the profile is actually fixed. */
const PROFILE_LINK: Record<string, { to: string; labelKey: string }> = {
  operational_area: { to: '/profile', labelKey: 'schemes.fixProfile' },
  farms: { to: '/farms', labelKey: 'schemes.addFarm' },
}

/** The failed rule with a numeric gap, if any: "yours 2.4 ha, scheme limit 2 ha" beats "no". */
function gapOf(results: RuleResult[]): RuleResult | undefined {
  return results.find((r) => r.outcome === 'fail' && r.gap)
}

function SchemeCard({ row }: { row: Evaluation }) {
  const { t } = useTranslation()
  const { scheme, results } = row
  const gapRule = gapOf(results)
  const missing = row.needs_profile_fields.filter((f) => PROFILE_LINK[f])
  const unanswered = row.needs_questions.length
  // Nothing the farmer can answer or fix: the decision is the State agency's, so say that instead
  // of "a few answers are still missing".
  const agencyDecides = row.summary === 'more_info_needed' && unanswered === 0 && row.needs_profile_fields.length === 0

  return (
    <Card as="li" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-xl">{t(scheme.name_i18n_key)}</h3>
        <StatusPill tone={summaryTone(row.summary)}>
          {t(agencyDecides ? 'schemes.summary.depends_on_authority' : row.summary_i18n_key)}
        </StatusPill>
      </div>
      <p className="text-sm muted">{t(scheme.summary_i18n_key)}</p>

      {scheme.benefit_value_rs && scheme.benefit_period_i18n_key && (
        <p className="font-semibold">
          {t('schemes.benefitValue', {
            value: Number(scheme.benefit_value_rs).toLocaleString('en-IN'),
            period: t(scheme.benefit_period_i18n_key),
          })}
        </p>
      )}

      {/* Group 3 must show the failed rule and the numeric gap, not only a verdict. */}
      {gapRule?.gap && (
        <p className="text-sm">
          <span className="font-semibold">{t(gapRule.gap.label_i18n_key)}: </span>
          {t('schemes.gap', {
            value: gapRule.gap.value,
            limit: gapRule.gap.limit,
            unit: t(gapRule.gap.unit_i18n_key),
          })}
        </p>
      )}

      {/* Group 2 must name what is missing in plain language and link to where it is fixed. */}
      {unanswered > 0 && <p className="text-sm">{t('schemes.missingAnswers', { count: unanswered })}</p>}
      {missing.map((field) => (
        <p key={field} className="text-sm">
          {t(`schemes.missingProfile.${field}`)}{' '}
          <Link to={PROFILE_LINK[field].to} className="underline">
            {t(PROFILE_LINK[field].labelKey)}
          </Link>
        </p>
      ))}

      <Link to={`/schemes/${scheme.code}`} className="btn btn-outline w-full">
        {t('schemes.open')}
      </Link>
    </Card>
  )
}

export function SchemesPage() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const [query, setQuery] = useState('')
  const [asking, setAsking] = useState(false)

  const list = useQuery({
    queryKey: ['schemes', 'eligibility'],
    queryFn: () =>
      api<{
        schemes: Evaluation[]
        coverage: Coverage
        newly_eligible: NewlyEligible[]
      }>('/schemes/eligibility/'),
  })

  // Information-only entries: a second list, never mixed into the rule-checked one.
  const catalogue = useQuery({
    queryKey: ['schemes', 'catalogue'],
    queryFn: () => api<CatalogueResponse>('/schemes/catalogue/'),
  })

  // Dismissing marks the notification read on the server, so it stays dismissed on the next
  // phone and does not come back on a reload.
  const dismiss = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/mark-read/`, { method: 'POST' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['schemes'] }),
  })

  const rows = list.data?.schemes ?? []
  const coverage = list.data?.coverage
  const newly = list.data?.newly_eligible ?? []
  const newlyNames = newly
    .flatMap((n) => n.scheme_codes)
    .map((code) => rows.find((r) => r.scheme.code === code))
    .filter((r): r is Evaluation => Boolean(r))
    .map((r) => t(r.scheme.name_i18n_key))

  // One list, every scheme, searched in the language on screen (name, one-line summary, issuer).
  const needle = query.trim().toLowerCase()
  const shown = useMemo(() => {
    const hay = (r: Evaluation) =>
      [t(r.scheme.name_i18n_key), t(r.scheme.summary_i18n_key), r.scheme.authority].join(' ').toLowerCase()
    return rows
      .filter((r) => !needle || hay(r).includes(needle))
      .sort((a, b) => ORDER[a.summary] - ORDER[b.summary])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, needle, i18n.language])
  const unanswered = new Set(rows.flatMap((r) => r.needs_questions)).size

  // The same box searches both sets. Without a search only the suggested entries show.
  const entries = catalogue.data?.entries ?? []
  const suggested = new Set(catalogue.data?.suggested ?? [])
  const shownEntries = entries.filter((e) =>
    needle
      ? [e.name, e.department, e.benefit_text, e.tags.join(' ')].join(' ').toLowerCase().includes(needle)
      : suggested.has(e.code),
  )

  return (
    <div className="space-y-4">
      <PageHeader title={t('schemes.title')} />
      <p className="muted">{t('schemes.subtitle')}</p>

      <div role="search">
        <label htmlFor="scheme-search" className="sr-only">{t('schemes.search.label')}</label>
        <input
          id="scheme-search" type="search" className="input" value={query}
          onChange={(e) => setQuery(e.target.value)} placeholder={t('schemes.search.placeholder')}
          enterKeyHint="search" autoComplete="off" maxLength={80}
        />
      </div>

      {/* One step to see which schemes suit the farmer: answer the questions once, here. */}
      {unanswered > 0 && (
        <Card className="space-y-2">
          <h2 className="text-lg">{t('schemes.ask.title')}</h2>
          <p className="text-sm muted">{t('schemes.ask.body', { count: unanswered })}</p>
          <Button variant="accent" block onClick={() => setAsking(true)}>{t('schemes.ask.button')}</Button>
        </Card>
      )}

      {/* "Adding your details made you eligible for N more schemes" - the binding spec's notice. */}
      {newly.length > 0 && newlyNames.length > 0 && (
        <Card className="space-y-2 border-2 border-leaf">
          <p className="font-semibold">
            {t('schemes.newlyEligible', { count: newlyNames.length })}
          </p>
          <p className="text-sm">{newlyNames.join(', ')}</p>
          <p className="text-sm muted">{t('schemes.newlyEligibleHint')}</p>
          <Button
            variant="secondary"
            block
            loading={dismiss.isPending}
            onClick={() => newly.forEach((n) => dismiss.mutate(n.id))}
          >
            {t('schemes.dismiss')}
          </Button>
        </Card>
      )}

      {list.isLoading && <SkeletonCards />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.isSuccess && rows.length === 0 && (
        <EmptyState title={t('schemes.empty')} hint={t('schemes.emptyHint')} />
      )}
      {list.isSuccess && rows.length > 0 && (
        <p role="status" className="text-sm muted">{t('schemes.search.count', { count: shown.length + (needle ? shownEntries.length : 0) })}</p>
      )}
      {list.isSuccess && rows.length > 0 && shown.length === 0 && shownEntries.length === 0 && (
        <EmptyState title={t('schemes.search.none', { q: query.trim() })} hint={t('schemes.search.noneHint')} />
      )}

      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {shown.map((row) => (
          <SchemeCard key={row.scheme.id} row={row} />
        ))}
      </ul>

      <CatalogueSection entries={shownEntries} searching={needle !== ''} />

      {/* Never imply full India coverage: say what is here, when it was read, and where the rest is. */}
      {coverage && (
        <Card className="space-y-1">
          <p className="text-sm">
            {t(coverage.states.length === 0 ? 'schemes.coverageCentralOnly' : 'schemes.coverage', {
              count: coverage.count,
              states: coverage.states
                // A state arrives as its English name from the registry. Translate the ones we
                // know; fall back to the raw name rather than throwing, so adding a state to the
                // registry never blanks the coverage line.
                .map((s) => t(`states.${s.toLowerCase()}`, { defaultValue: s }))
                .join(', '),
              date: coverage.last_updated ? dateOnly(coverage.last_updated, i18n.language) : '',
            })}
          </p>
          <p className="text-sm muted">{t('schemes.coverageHint')}</p>
          <a className="inline-flex min-h-[44px] items-center text-sm underline" href={coverage.directory_url} target="_blank" rel="noreferrer">
            {t('schemes.coverageLink')}
          </a>
        </Card>
      )}
      {asking && <DeclarationsSheet onClose={() => setAsking(false)} />}
    </div>
  )
}
