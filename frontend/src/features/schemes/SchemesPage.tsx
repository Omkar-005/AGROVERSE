import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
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
import type { Coverage, Evaluation, GroupSummary, NewlyEligible, RuleResult } from './types'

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

  return (
    <Card as="li" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-xl">{t(scheme.name_i18n_key)}</h3>
        <StatusPill tone={summaryTone(row.summary)}>{t(row.summary_i18n_key)}</StatusPill>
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
  const [showRejected, setShowRejected] = useState(false)

  const list = useQuery({
    queryKey: ['schemes', 'eligibility'],
    queryFn: () =>
      api<{
        schemes: Evaluation[]
        groups: GroupSummary[]
        coverage: Coverage
        newly_eligible: NewlyEligible[]
      }>('/schemes/eligibility/'),
  })

  // Dismissing marks the notification read on the server, so it stays dismissed on the next
  // phone and does not come back on a reload.
  const dismiss = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/mark-read/`, { method: 'POST' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['schemes'] }),
  })

  const rows = list.data?.schemes ?? []
  const groups = list.data?.groups ?? []
  const coverage = list.data?.coverage
  const newly = list.data?.newly_eligible ?? []
  const newlyNames = newly
    .flatMap((n) => n.scheme_codes)
    .map((code) => rows.find((r) => r.scheme.code === code))
    .filter((r): r is Evaluation => Boolean(r))
    .map((r) => t(r.scheme.name_i18n_key))

  return (
    <div className="space-y-4">
      <PageHeader title={t('schemes.title')} />
      <p className="muted">{t('schemes.subtitle')}</p>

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

      {groups.map((group) => {
        const inGroup = rows.filter((r) => r.group === group.code)
        const collapsible = group.code === 'not_eligible'
        if (collapsible && inGroup.length === 0) return null
        return (
          <section key={group.code} className="space-y-3">
            <h2 className="text-xl font-semibold">{t(group.i18n_key, { count: group.count })}</h2>
            {group.code === 'potentially_eligible' && inGroup.length === 0 && (
              <p className="muted">{t('schemes.groups.emptyEligible')}</p>
            )}
            {/* Not-eligible is collapsed by default: it is the least useful group and the longest. */}
            {collapsible ? (
              <>
                <button
                  type="button"
                  className="btn btn-secondary w-full"
                  aria-expanded={showRejected}
                  onClick={() => setShowRejected((v) => !v)}
                >
                  {t(showRejected ? 'schemes.hideNotEligible' : 'schemes.showNotEligible')}
                </button>
                {showRejected && (
                  <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {inGroup.map((row) => (
                      <SchemeCard key={row.scheme.id} row={row} />
                    ))}
                  </ul>
                )}
              </>
            ) : (
              <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {inGroup.map((row) => (
                  <SchemeCard key={row.scheme.id} row={row} />
                ))}
              </ul>
            )}
          </section>
        )
      })}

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
          <a className="text-sm underline" href={coverage.directory_url} target="_blank" rel="noreferrer">
            {t('schemes.coverageLink')}
          </a>
        </Card>
      )}
    </div>
  )
}
