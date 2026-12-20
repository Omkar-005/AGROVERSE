import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { DemoBadge } from '../../components/DemoBadge'
import { MapView } from '../../components/LazyMap'
import { MarketTabs } from '../../components/MarketTabs'
import { PageHeader } from '../../components/PageHeader'
import { Pager } from '../../components/Pager'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Chips, Segmented } from '../../components/ui/Controls'
import { Icon } from '../../components/ui/Icon'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api, errorMessages } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { toLatLng } from '../../lib/geo'
import type { Page } from '../../lib/types'
import { ListingForm } from './ListingForm'
import { PhotoSheet } from './PhotoSheet'
import { OfferSheet, OrderSheet } from './TradeSheets'
import type { Crop, Listing } from './types'
import { cropName, unitName } from './units'
import { money, qty } from '../../lib/format'

function Availability({ l }: { l: Listing }) {
  const { t } = useTranslation()
  const total = Number(l.quantity)
  const pct = total > 0 ? Math.round((Number(l.available_quantity) / total) * 100) : 0
  return (
    <div className="space-y-1">
      <p className="font-semibold">{t('listings.availableQty', { qty: qty(l.available_quantity), unit: unitName(t, l.unit) })}</p>
      <div className="h-2.5 overflow-hidden rounded-full bg-[#EFE9D8]" aria-hidden="true">
        <div className="h-full rounded-full bg-field" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-sm muted">{t('listings.ofTotal', { total: qty(l.quantity), unit: unitName(t, l.unit) })}</p>
    </div>
  )
}

export function ListingsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [page, setPage] = useState(1)
  const [crop, setCrop] = useState('')
  const [view, setView] = useState<'list' | 'map'>('list')
  const [adding, setAdding] = useState(params.get('new') === '1')
  const [ordering, setOrdering] = useState<Listing | null>(null)
  const [offering, setOffering] = useState<Listing | null>(null)
  const [photoFor, setPhotoFor] = useState<Listing | null>(null)
  const isFarmer = user?.role === 'farmer'
  const isBuyer = user?.role === 'agri_buyer'

  const crops = useQuery({ queryKey: ['crops'], queryFn: () => api<Crop[]>('/market/crops/'), staleTime: Infinity })
  const listings = useQuery({
    queryKey: ['listings', page, crop],
    queryFn: () => api<Page<Listing>>(`/market/listings/?page=${page}${crop ? `&crop=${crop}` : ''}`),
    placeholderData: (prev) => prev,
  })
  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'publish' | 'close' }) =>
      api(`/market/listings/${id}/${action}/`, { method: 'POST' }),
    onSuccess: (_d, v) => {
      toast(t(v.action === 'publish' ? 'listings.published' : 'listings.closed'))
      return qc.invalidateQueries({ queryKey: ['listings'] })
    },
    onError: (e) => toast(errorMessages(e)[0] ?? t('errors.generic'), 'err'),
  })
  const rows = listings.data?.results ?? []
  const closeForm = () => {
    setAdding(false)
    if (params.has('new')) setParams({}, { replace: true })
  }

  if (adding) {
    return (
      <div className="space-y-4">
        <PageHeader title={t('listings.mine')} />
        <ListingForm onDone={closeForm} />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title={isFarmer ? t('listings.mine') : t('listings.browse')}
        thumbAction
        action={isFarmer && <Button variant="accent" icon="plus" onClick={() => setAdding(true)}>{t('listings.add')}</Button>}
      />
      <MarketTabs />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label={t('listings.viewLabel')} value={view} onChange={setView}
          options={[{ value: 'list', label: t('listings.viewList'), icon: 'list' }, { value: 'map', label: t('listings.viewMap'), icon: 'map' }]}
        />
      </div>
      <Chips
        label={t('listings.crop')} value={crop} onChange={(v) => { setCrop(v); setPage(1) }}
        options={[{ value: '', label: t('listings.allCrops') }, ...(crops.data ?? []).map((c) => ({ value: c.code, label: cropName(t, c.code) }))]}
      />

      {listings.isLoading && <SkeletonCards />}
      {listings.isError && <ErrorState error={listings.error} onRetry={() => void listings.refetch()} />}
      {listings.isSuccess && rows.length === 0 && (
        <EmptyState
          title={t('listings.empty')} hint={isFarmer ? t('listings.emptyHint') : t('listings.emptyBuyerHint')}
          action={isFarmer ? <Button variant="accent" icon="plus" onClick={() => setAdding(true)}>{t('listings.add')}</Button> : undefined}
        />
      )}

      {view === 'map' && rows.length > 0 && (
        <MapView
          zoom={8}
          points={rows.map((l) => {
            const [lat, lng] = toLatLng(l.location)
            return { id: l.id, lat, lng, label: `${cropName(t, l.crop)} · ₹${money(l.price_per_unit)}` }
          })}
        />
      )}

      {view === 'list' && (
        <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {rows.map((l) => (
            <Card as="li" key={l.id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h2 className="text-xl">{cropName(t, l.crop)}<DemoBadge show={l.is_demo_data} /></h2>
                <StatusPill tone={l.status === 'open' ? 'ok' : l.status === 'draft' ? 'warn' : 'neutral'}>{t('listings.status.' + l.status)}</StatusPill>
              </div>
              <p className="text-2xl font-bold text-soil">{t('listings.pricePer', { price: money(l.price_per_unit), unit: unitName(t, l.unit) })}</p>
              <Availability l={l} />
              <div className="flex flex-wrap gap-2">
                <StatusPill tone="neutral" icon="leaf">{t('listings.gradeN', { g: l.grade })}</StatusPill>
                {!isFarmer && <StatusPill tone="info" icon="user">{l.farmer_name}</StatusPill>}
              </div>
              <p className="flex items-center gap-1.5 text-sm muted"><Icon name="pin" size={18} />{l.location_name || t('listings.placeUnnamed')}</p>

              {isFarmer && l.status !== 'closed' && (
                <Button variant="secondary" icon="camera" block onClick={() => setPhotoFor(l)}>
                  {t('photos.button', { count: l.photos?.length ?? 0 })}
                  {l.status === 'draft' && (l.photos?.length ?? 0) === 0 && ` · ${t('photos.required')}`}
                </Button>
              )}
              {isFarmer && l.status === 'draft' && (l.photos?.length ?? 0) === 0 && (
                <p id={`need-photo-${l.id}`} className="rounded-[var(--radius-control)] bg-tint-warn p-3 text-sm">{t('photos.needOne')}</p>
              )}
              {isFarmer && l.status === 'draft' && (
                <Button
                  variant="accent" icon="check" block
                  disabled={(l.photos?.length ?? 0) === 0}
                  aria-describedby={(l.photos?.length ?? 0) === 0 ? `need-photo-${l.id}` : undefined}
                  onClick={() => act.mutate({ id: l.id, action: 'publish' })}
                >{t('listings.publish')}</Button>
              )}
              {isFarmer && l.status === 'open' && (
                <Button variant="secondary" block onClick={() => act.mutate({ id: l.id, action: 'close' })}>{t('listings.close')}</Button>
              )}
              {isBuyer && l.status === 'open' && Number(l.available_quantity) > 0 && (
                <div className="grid gap-2 sm:grid-cols-2">
                  <Button variant="accent" icon="receipt" onClick={() => setOrdering(l)}>{t('listings.placeOrder')}</Button>
                  <Button variant="secondary" icon="swap" onClick={() => setOffering(l)}>{t('offers.make')}</Button>
                </div>
              )}
            </Card>
          ))}
        </ul>
      )}
      <Pager page={page} data={listings.data} onChange={setPage} />
      <OrderSheet key={ordering?.id ?? 'o'} listing={ordering} onClose={() => setOrdering(null)} />
      <OfferSheet key={offering?.id ?? 'f'} listing={offering} onClose={() => setOffering(null)} />
      <PhotoSheet key={photoFor?.id ?? 'p'} listing={photoFor} onClose={() => setPhotoFor(null)} />
    </div>
  )
}
