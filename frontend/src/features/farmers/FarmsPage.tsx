import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { MapView } from '../../components/MapView'
import { Pager } from '../../components/Pager'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { formatPoint, toLatLng } from '../../lib/geo'
import type { Farm, Page } from '../../lib/types'
import { FarmForm } from './FarmForm'

export function FarmsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<Farm | 'new' | null>(null)
  const isFarmer = user?.role === 'farmer'

  const farms = useQuery({
    queryKey: ['farms', page],
    queryFn: () => api<Page<Farm>>(`/farms/?page=${page}`),
    placeholderData: (prev) => prev,
  })
  const remove = useMutation({
    mutationFn: (id: string) => api(`/farms/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['farms'] }),
  })

  const rows = farms.data?.results ?? []

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-semibold">{t('farms.title')}</h2>
        {isFarmer && editing === null && (
          <button className="btn bg-kisanmandi" onClick={() => setEditing('new')}>
            {t('farms.add')}
          </button>
        )}
      </div>
      {user?.role === 'fpo' && <p className="text-sm text-muted">{t('farms.memberNote')}</p>}

      {editing !== null && (
        <FarmForm
          key={editing === 'new' ? 'new' : editing.id}
          farm={editing === 'new' ? undefined : editing}
          onDone={() => setEditing(null)}
        />
      )}

      {farms.isLoading && <p>{t('common.loading')}</p>}
      <ErrorList error={farms.error ?? remove.error} />

      {rows.length > 0 && (
        <MapView
          points={rows.map((f) => {
            const [lat, lng] = toLatLng(f.location)
            return { id: f.id, lat, lng, label: f.name }
          })}
          zoom={9}
        />
      )}
      {farms.isSuccess && rows.length === 0 && <p className="text-muted">{t('farms.empty')}</p>}

      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {rows.map((f) => (
          <li key={f.id} className="card space-y-1">
            <p className="font-semibold">
              {f.name}
              <DemoBadge show={f.is_demo_data} />
            </p>
            {!isFarmer && <p className="text-sm text-muted">{t('farms.owner')}: {f.farmer_name}</p>}
            <p className="text-sm text-muted">{formatPoint(f.location)}</p>
            {f.area && <p className="text-sm">{f.area} {f.area_unit}</p>}
            {f.irrigation_source && (
              <p className="text-sm">{t(`farms.irrigationOptions.${f.irrigation_source}`, f.irrigation_source)}</p>
            )}
            {isFarmer && (
              <div className="flex gap-2 pt-2">
                <button className="btn btn-outline" onClick={() => setEditing(f)}>
                  {t('common.edit')}
                </button>
                <button
                  className="btn btn-outline text-red-700"
                  onClick={() => window.confirm(t('farms.confirmDelete')) && remove.mutate(f.id)}
                >
                  {t('common.delete')}
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <Pager page={page} data={farms.data} onChange={setPage} />
    </div>
  )
}
