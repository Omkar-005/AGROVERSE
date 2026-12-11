import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'
import { PageHeader } from '../../components/PageHeader'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Icon } from '../../components/ui/Icon'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { api } from '../../lib/api'
import { dateOnly } from '../../lib/format'
import { DeclarationsSheet } from './DeclarationsSheet'
import { outcomeTone, summaryTone } from './summary'
import type { Evaluation } from './types'

export function SchemeDetailPage() {
  const { code = '' } = useParams()
  const { t, i18n } = useTranslation()
  const [asking, setAsking] = useState(false)

  const query = useQuery({
    queryKey: ['schemes', 'eligibility', code],
    queryFn: () => api<Evaluation>(`/schemes/${code}/eligibility/`),
  })

  if (query.isLoading) return <SkeletonCards />
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />
  const evaluation = query.data
  if (!evaluation) return null
  const { scheme, results, warning_i18n_keys: warnings, needs_questions: needs } = evaluation

  return (
    <div className="space-y-4">
      <Link to="/schemes" className="inline-flex items-center gap-1 text-sm">
        <Icon name="back" size={16} />
        {t('schemes.back')}
      </Link>
      <PageHeader title={t(scheme.name_i18n_key)} />

      <Card className="space-y-3">
        <StatusPill tone={summaryTone(evaluation.summary)}>
          {t(evaluation.summary_i18n_key)}
        </StatusPill>
        <p>{t(scheme.summary_i18n_key)}</p>
        {/* The recovery warning sits beside the result, not in small print at the bottom: it is
            part of what the result means, not a disclaimer about it. */}
        {warnings.map((w) => (
          <p key={w} className="rounded-xl bg-tint-warn px-3 py-2 text-sm text-soil">
            {t(w)}
          </p>
        ))}
        {needs.length > 0 && (
          <Button variant="accent" icon="list" block onClick={() => setAsking(true)}>
            {t(results.some((r) => r.self_declared) ? 'schemes.answerMore' : 'schemes.answerQuestions')}
          </Button>
        )}
      </Card>

      <Card className="space-y-3">
        <h2 className="text-xl">{t('schemes.whyThis')}</h2>
        <ul className="space-y-3">
          {results.map((r, i) => (
            <li key={`${r.rule_code}-${i}`} className="space-y-1">
              <StatusPill tone={outcomeTone(r.outcome, r.remediable)}>
                {t(r.message_i18n_key, r.params)}
              </StatusPill>
              {r.source_clause && (
                <p className="text-sm muted">{t('schemes.clause', { clause: r.source_clause })}</p>
              )}
            </li>
          ))}
        </ul>
      </Card>

      <Card className="space-y-2">
        <h2 className="text-xl">{t('schemes.benefit')}</h2>
        <ul className="list-disc space-y-1 pl-5">
          {scheme.benefit_i18n_keys.map((k) => (
            <li key={k}>{t(k)}</li>
          ))}
        </ul>
      </Card>

      {scheme.document_i18n_keys.length > 0 && (
        <Card className="space-y-2">
          <h2 className="text-xl">{t('schemes.whatYouNeed')}</h2>
          <ul className="list-disc space-y-1 pl-5">
            {scheme.document_i18n_keys.map((k) => (
              <li key={k}>{t(k)}</li>
            ))}
          </ul>
        </Card>
      )}

      <Card className="space-y-2">
        <h2 className="text-xl">{t('schemes.whereToApply')}</h2>
        <p>{t(scheme.apply_route_i18n_key)}</p>
        {/* No apply button. AGROVERSE never submits an application on the farmer's behalf. */}
        <p className="text-sm muted">{t('schemes.weDoNotApply')}</p>
        {scheme.apply_url && (
          <a
            className="btn btn-outline w-full"
            href={scheme.apply_url}
            target="_blank"
            rel="noreferrer"
          >
            {t('schemes.openPortal')}
          </a>
        )}
      </Card>

      {scheme.unknown_i18n_keys.length > 0 && (
        <Card className="space-y-2">
          <h2 className="text-xl">{t('schemes.notKnownHere')}</h2>
          <p className="text-sm muted">{t('schemes.notKnownHereHint')}</p>
          <ul className="list-disc space-y-1 pl-5">
            {scheme.unknown_i18n_keys.map((k) => (
              <li key={k}>{t(k)}</li>
            ))}
          </ul>
        </Card>
      )}

      <Card className="space-y-1">
        <h2 className="text-xl">{t('schemes.source')}</h2>
        <p className="text-sm">{scheme.source_citation}</p>
        <p className="text-sm muted">
          {t('schemes.readOn', { date: dateOnly(scheme.source_read_on, i18n.language) })}
        </p>
      </Card>

      {asking && <DeclarationsSheet only={needs} onClose={() => setAsking(false)} />}
    </div>
  )
}
