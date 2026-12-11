import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { PageHeader } from '../../components/PageHeader'
import { Card } from '../../components/ui/Card'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { api } from '../../lib/api'
import { summaryTone } from './summary'
import type { Evaluation } from './types'

export function SchemesPage() {
  const { t } = useTranslation()
  const list = useQuery({
    queryKey: ['schemes', 'eligibility'],
    queryFn: () => api<{ schemes: Evaluation[] }>('/schemes/eligibility/'),
  })
  const rows = list.data?.schemes ?? []

  return (
    <div className="space-y-4">
      <PageHeader title={t('schemes.title')} />
      <p className="muted">{t('schemes.subtitle')}</p>
      {list.isLoading && <SkeletonCards />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.isSuccess && rows.length === 0 && (
        <EmptyState title={t('schemes.empty')} hint={t('schemes.emptyHint')} />
      )}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map(({ scheme, summary, summary_i18n_key }) => (
          <Card as="li" key={scheme.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="text-xl">{t(scheme.name_i18n_key)}</h2>
              <StatusPill tone={summaryTone(summary)}>{t(summary_i18n_key)}</StatusPill>
            </div>
            <p className="text-sm muted">{t(scheme.summary_i18n_key)}</p>
            <p className="text-sm muted">
              {t(scheme.level === 'state' ? 'schemes.level.state' : 'schemes.level.central')}
            </p>
            <Link to={`/schemes/${scheme.code}`} className="btn btn-outline w-full">
              {t('schemes.open')}
            </Link>
          </Card>
        ))}
      </ul>
    </div>
  )
}
