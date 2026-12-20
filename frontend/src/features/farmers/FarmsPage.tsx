import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { MapView } from '../../components/LazyMap'
import { PageHeader } from '../../components/PageHeader'
import { Pager } from '../../components/Pager'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Icon } from '../../components/ui/Icon'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { formatPoint, toLatLng } from '../../lib/geo'
import type { Farm, Page } from '../../lib/types'
import { FarmForm } from './FarmForm'

export function FarmsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<Farm | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Farm | null>(null)
  const isFarmer = user?.role === 'farmer'

  const farms = useQuery({
    queryKey: ['farms', page],
    queryFn: () => api<Page<Farm>>(`/farms/?page=${page}`),
    placeholderData: (prev) => prev,
  })
  const remove = useMutation({
    mutationFn: (id: string) => api(`/farms/${id}/`, { method: 'DELETE' }),
    onSuccess: () => {
      setDeleting(null)
      toast(t('farms.deleted'))
      return qc.invalidateQueries({ queryKey: ['farms'] })
    },
  })
  const rows = farms.data?.results ?? []

  if (editing !== null) {
    return (
      <div className="space-y-4">
        <PageHeader title={t('farms.title')} />
        <FarmForm key={editing === 'new' ? 'new' : editing.id} farm={editing === 'new' ? undefined : editing} onDone={() => setEditing(null)} />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title={isFarmer ? t('farms.title') : t('nav.memberFarms')}
        thumbAction
        action={isFarmer && <Button variant="accent" icon="plus" onClick={() => setEditing('new')}>{t('farms.add')}</Button>}
      />
      {user?.role === 'fpo' && <p className="muted">{t('farms.memberNote')}</p>}
      {farms.isLoading && <SkeletonCards />}
      {farms.isError && <ErrorState error={farms.error} onRetry={() => void farms.refetch()} />}
      {farms.isSuccess && rows.length === 0 && (
        <EmptyState
          title={t('farms.empty')} hint={isFarmer ? t('farms.emptyHint') : undefined}
          action={isFarmer ? <Button variant="accent" icon="plus" onClick={() => setEditing('new')}>{t('farms.add')}</Button> : undefined}
        />
      )}
      {rows.length > 0 && (
        <MapView
          points={rows.map((f) => {
            const [lat, lng] = toLatLng(f.location)
            return { id: f.id, lat, lng, label: f.name }
          })}
          zoom={9}
        />
      )}
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {rows.map((f) => (
          <Card as="li" key={f.id} className="space-y-2">
            <p className="flex items-center gap-2 text-lg font-bold">
              <Icon name="sprout" className="text-field" />
              <span>{f.name}<DemoBadge show={f.is_demo_data} /></span>
            </p>
            {!isFarmer && <p className="muted">{t('farms.owner')}: {f.farmer_name}</p>}
            <p className="flex items-center gap-1.5 muted"><Icon name="pin" size={18} />{formatPoint(f.location)}</p>
            <div className="flex flex-wrap gap-2">
              {f.area && <StatusPill tone="neutral" icon="layers">{f.area} {f.area_unit}</StatusPill>}
              {f.irrigation_source && (
                <StatusPill tone="info">{t(`farms.irrigationOptions.${f.irrigation_source}`, f.irrigation_source)}</StatusPill>
              )}
            </div>
            {isFarmer && (
              <div className="grid grid-cols-2 gap-2 pt-1">
                <Button variant="secondary" onClick={() => setEditing(f)}>{t('common.edit')}</Button>
                <Button variant="secondary" className="!border-chilli !text-chilli" onClick={() => setDeleting(f)}>{t('common.delete')}</Button>
              </div>
            )}
          </Card>
        ))}
      </ul>
      <Pager page={page} data={farms.data} onChange={setPage} />

      <Sheet open={!!deleting} title={t('farms.deleteTitle')} onClose={() => setDeleting(null)}>
        <p className="mb-4 font-semibold">{t('farms.deleteBody', { name: deleting?.name })}</p>
        <ErrorList error={remove.error} />
        <div className="mt-3 grid gap-6 sm:grid-cols-2 sm:gap-2">
          <Button variant="danger" icon="x" loading={remove.isPending} onClick={() => deleting && remove.mutate(deleting.id)}>{t('common.delete')}</Button>
          <Button variant="secondary" onClick={() => setDeleting(null)}>{t('common.cancel')}</Button>
        </div>
      </Sheet>
    </div>
  )
}
