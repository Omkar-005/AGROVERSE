import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../../components/DemoBadge'
import { MapView } from '../../components/LazyMap'
import { PageHeader } from '../../components/PageHeader'
import { Pager } from '../../components/Pager'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Chips, Segmented } from '../../components/ui/Controls'
import { Icon } from '../../components/ui/Icon'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { money, qty } from '../../lib/format'
import { toLatLng } from '../../lib/geo'
import type { Page } from '../../lib/types'
import { BookingSheet } from './BookingSheet'
import { EquipmentTabs } from './EquipmentTabs'
import type { Category, Resource } from './types'

export function EquipmentPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [category, setCategory] = useState('')
  const [view, setView] = useState<'list' | 'map'>('list')
  const [page, setPage] = useState(1)
  const [near, setNear] = useState<{ lat: number; lng: number } | null>(null)
  const [geoFailed, setGeoFailed] = useState(false)
  const [booking, setBooking] = useState<Resource | null>(null)
  const canBook = user?.role === 'farmer' || user?.role === 'fpo'

  const cats = useQuery({ queryKey: ['resource-categories'], queryFn: () => api<Category[]>('/equipment/categories/'), staleTime: Infinity })
  const q = new URLSearchParams({ page: String(page) })
  if (category) q.set('category', category)
  if (near) { q.set('lat', String(near.lat)); q.set('lng', String(near.lng)); q.set('radius_km', '100') }
  const res = useQuery({
    queryKey: ['resources', page, category, near],
    queryFn: () => api<Page<Resource>>(`/equipment/resources/?${q}`),
    placeholderData: (prev) => prev,
  })
  const rows = res.data?.results ?? []

  const locate = () =>
    navigator.geolocation?.getCurrentPosition(
      (p) => { setGeoFailed(false); setNear({ lat: p.coords.latitude, lng: p.coords.longitude }); setPage(1) },
      () => setGeoFailed(true), // GPS fails in the field: the list still works without it
      { timeout: 8000 },
    ) ?? setGeoFailed(true)

  return (
    <div className="space-y-4">
      <PageHeader title={t('equipment.title')} />
      <EquipmentTabs />
      <Chips
        label={t('equipment.category')} value={category} onChange={(v) => { setCategory(v); setPage(1) }}
        options={[{ value: '', label: t('equipment.all') }, ...(cats.data ?? []).map((c) => ({ value: c.code, label: t('resourceCategories.' + c.code) }))]}
      />
      <div className="flex flex-wrap items-center gap-3">
        <Segmented
          label={t('listings.viewLabel')} value={view} onChange={setView}
          options={[{ value: 'list', label: t('listings.viewList'), icon: 'list' }, { value: 'map', label: t('listings.viewMap'), icon: 'map' }]}
        />
        <Button variant="secondary" icon="pin" onClick={near ? () => setNear(null) : locate}>
          {near ? t('equipment.clearNear') : t('equipment.nearMe')}
        </Button>
      </div>
      {geoFailed && <p role="status" className="text-sm font-semibold text-chilli">{t('equipment.noGps')}</p>}

      {res.isLoading && <SkeletonCards />}
      {res.isError && <ErrorState error={res.error} onRetry={() => void res.refetch()} />}
      {res.isSuccess && rows.length === 0 && <EmptyState title={t('equipment.empty')} hint={t('equipment.emptyHint')} />}

      {view === 'map' && rows.length > 0 && (
        <>
          <MapView
            zoom={9}
            points={rows.map((r) => { const [lat, lng] = toLatLng(r.location); return { id: r.id, lat, lng, label: `${r.name} · ₹${money(r.rate)}` } })}
          />
          <p className="text-sm muted">{t('equipment.mapFallback')}</p>
        </>
      )}

      {/* The list is always rendered: it is the fallback when tiles or GPS fail. */}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map((r) => (
          <Card as="li" key={r.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="text-xl">{r.name}<DemoBadge show={r.is_demo_data} /></h2>
              <StatusPill tone="info">{t('resourceCategories.' + r.category)}</StatusPill>
            </div>
            <p className="text-2xl font-bold text-soil">₹{money(r.rate)} <span className="text-base font-semibold muted">/ {t('equipment.unit.' + r.rate_unit)}</span></p>
            {r.capacity_quantity && (
              <p className="font-semibold">
                {r.category_kind === 'labour'
                  ? t('equipment.crewOf', { n: qty(r.capacity_quantity) })
                  : t('equipment.capacity', { cap: money(r.capacity_quantity), unit: r.capacity_unit })}
              </p>
            )}
            <p className="flex items-center gap-1.5 text-sm muted">
              <Icon name="pin" size={18} />
              {[r.district, r.distance_km !== null ? t('equipment.kmAway', { km: r.distance_km }) : null].filter(Boolean).join(' · ') || r.owner_name}
            </p>
            <p className="text-sm muted">{t('equipment.by', { name: r.owner_name })}</p>
            {canBook && <Button variant="accent" icon="receipt" block onClick={() => setBooking(r)}>{t('equipment.requestBooking')}</Button>}
          </Card>
        ))}
      </ul>
      <Pager page={page} data={res.data} onChange={setPage} />
      <BookingSheet resource={booking} onClose={() => setBooking(null)} />
    </div>
  )
}
