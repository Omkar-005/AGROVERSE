import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { DemoBadge } from '../../components/DemoBadge'
import { PageHeader } from '../../components/PageHeader'
import { Card } from '../../components/ui/Card'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { api } from '../../lib/api'
import { dateOnly, qty } from '../../lib/format'
import type { Page } from '../../lib/types'
import { cropName, unitName } from '../market/units'
import type { Batch } from './types'

export function ResiduePage() {
  const { t, i18n } = useTranslation()
  const list = useQuery({ queryKey: ['residue'], queryFn: () => api<Page<Batch>>('/residue/batches/') })
  const rows = list.data?.results ?? []
  return (
    <div className="space-y-4">
      <PageHeader title={t('residue.title')} />
      {list.isLoading && <SkeletonCards />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.isSuccess && rows.length === 0 && <EmptyState title={t('residue.empty')} hint={t('residue.emptyHint')} />}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map((b) => (
          <Card as="li" key={b.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="text-xl">{cropName(t, b.crop)}<DemoBadge show={b.is_demo_data} /></h2>
              <StatusPill tone={b.quantity ? 'ok' : 'warn'}>{b.quantity ? t('residue.declared') : t('residue.toDeclare')}</StatusPill>
            </div>
            <p className="font-semibold">{t('residue.harvestedOn', { date: dateOnly(b.completed_on, i18n.language) })}</p>
            <p className="text-sm muted">
              {t('residue.fromFarms', { count: b.farm_count })}
              {b.quantity && ` · ${qty(b.quantity)} ${unitName(t, b.unit ?? '')}`}
            </p>
            <Link to={`/residue/${b.id}`} className="btn btn-outline w-full">{t('residue.open')}</Link>
          </Card>
        ))}
      </ul>
    </div>
  )
}
