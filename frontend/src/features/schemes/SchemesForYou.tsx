import { useQuery } from '@tanstack/react-query'
import type { TFunction } from 'i18next'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Card } from '../../components/ui/Card'
import { Button } from '../../components/ui/Button'
import { Skeleton } from '../../components/ui/Skeleton'
import { ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { api } from '../../lib/api'
import { DeclarationsSheet } from './DeclarationsSheet'
import { summaryTone } from './summary'
import type { Evaluation, Question } from './types'

/** Where a missing piece of the profile is fixed, when it is not a question. */
const PROFILE_FIX: Record<string, string> = { operational_area: '/profile', farms: '/farms' }

/** The reason a scheme is ruled out: the first rule that failed for a reason the farmer cannot act on. */
function ruledOutReason(row: Evaluation, t: TFunction): string {
  const r = row.results.find((x) => x.outcome === 'fail' && !x.remediable)
  return r ? t(r.message_i18n_key, r.params) : t(row.summary_i18n_key)
}

/**
 * "Schemes for you": what the farmer's own answers say about each scheme, in three plain groups.
 * Every figure comes from the eligibility query, none is typed in. It never says "eligible" and
 * never applies on anyone's behalf - the likely group carries the recovery warning beside it.
 */
export function SchemesForYou() {
  const { t } = useTranslation()
  const [asking, setAsking] = useState<string | null>(null)

  const list = useQuery({
    queryKey: ['schemes', 'eligibility'],
    queryFn: () => api<{ schemes: Evaluation[] }>('/schemes/eligibility/'),
  })
  const catalogue = useQuery({
    queryKey: ['schemes', 'questions'],
    queryFn: () => api<{ questions: Question[] }>('/schemes/questions/'),
  })

  if (list.isLoading) return <Skeleton className="h-40 w-full" />
  if (list.isError) return <ErrorState error={list.error} onRetry={() => void list.refetch()} />

  const rows = list.data?.schemes ?? []
  const likely = rows.filter((r) => r.group === 'potentially_eligible')
  const ruledOut = rows.filter((r) => r.group === 'not_eligible')
  const unknown = rows.filter((r) => r.group === 'more_info_required')
  const text = (code: string) => {
    const q = catalogue.data?.questions.find((x) => x.code === code)
    return q ? t(q.i18n_key) : code
  }

  return (
    <Card className="space-y-4" data-testid="schemes-for-you">
      <div className="space-y-1">
        <h2 className="text-xl">{t('schemes.forYou.title')}</h2>
        <p className="text-sm muted">{t('schemes.forYou.intro')}</p>
      </div>
      {rows.length === 0 && <p className="muted">{t('schemes.forYou.none')}</p>}

      {rows.length > 0 && (
        <section className="space-y-2" aria-label={t('schemes.forYou.likely', { count: likely.length })}>
          <h3 className="font-semibold">{t('schemes.forYou.likely', { count: likely.length })}</h3>
          {likely.length === 0 && <p className="text-sm muted">{t('schemes.groups.emptyEligible')}</p>}
          <ul className="space-y-2">
            {likely.map((r) => (
              <li key={r.scheme.code}>
                <Link to={`/schemes/${r.scheme.code}`} className="flex min-h-[44px] items-center justify-between gap-2">
                  <span className="font-semibold">{t(r.scheme.name_i18n_key)}</span>
                  <StatusPill tone={summaryTone(r.summary)}>{t(r.summary_i18n_key)}</StatusPill>
                </Link>
              </li>
            ))}
          </ul>
          {likely.length > 0 && (
            <p className="rounded-xl bg-tint-warn px-3 py-2 text-sm text-soil">
              {t('schemes.warning.self_declared_recovery')}
            </p>
          )}
        </section>
      )}

      {rows.length > 0 && (
        <section className="space-y-2" aria-label={t('schemes.forYou.unknown', { count: unknown.length })}>
          <h3 className="font-semibold">{t('schemes.forYou.unknown', { count: unknown.length })}</h3>
          <ul className="space-y-3">
            {unknown.map((r) => {
              const first = r.needs_questions[0]
              const fix = r.needs_profile_fields.find((f) => PROFILE_FIX[f])
              return (
                <li key={r.scheme.code} className="space-y-1">
                  <Link to={`/schemes/${r.scheme.code}`} className="flex min-h-[44px] items-center font-semibold">
                    {t(r.scheme.name_i18n_key)}
                  </Link>
                  {first && (
                    <>
                      <p className="text-sm">{t('schemes.forYou.missing', { question: text(first) })}</p>
                      {r.needs_questions.length > 1 && (
                        <p className="text-sm muted">
                          {t('schemes.forYou.moreQuestions', { count: r.needs_questions.length - 1 })}
                        </p>
                      )}
                      <Button variant="secondary" block onClick={() => setAsking(first)}>
                        {t('schemes.forYou.answerNow')}
                      </Button>
                    </>
                  )}
                  {!first && fix && (
                    <p className="text-sm">
                      {t(`schemes.missingProfile.${fix}`)}{' '}
                      <Link to={PROFILE_FIX[fix]} className="underline">
                        {t(fix === 'farms' ? 'schemes.addFarm' : 'schemes.fixProfile')}
                      </Link>
                    </p>
                  )}
                  {!first && !fix && <p className="text-sm muted">{t(r.summary_i18n_key)}</p>}
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {ruledOut.length > 0 && (
        <section className="space-y-2" aria-label={t('schemes.forYou.ruledOut', { count: ruledOut.length })}>
          <h3 className="font-semibold">{t('schemes.forYou.ruledOut', { count: ruledOut.length })}</h3>
          <ul className="space-y-2">
            {ruledOut.map((r) => (
              <li key={r.scheme.code} className="space-y-1">
                <Link to={`/schemes/${r.scheme.code}`} className="flex min-h-[44px] items-center font-semibold">
                  {t(r.scheme.name_i18n_key)}
                </Link>
                <p className="text-sm">{ruledOutReason(r, t)}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <Link to="/schemes" className="btn btn-outline w-full">
        {t('schemes.forYou.all')}
      </Link>
      {asking && <DeclarationsSheet only={[asking]} onClose={() => setAsking(null)} />}
    </Card>
  )
}
