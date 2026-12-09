import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { MapView } from '../../components/MapView'
import { Pager } from '../../components/Pager'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { toLatLng } from '../../lib/geo'
import type { Page } from '../../lib/types'
import { ListingForm } from './ListingForm'
import type { Crop, Listing, Order } from './types'

function BuyBox({ listing }: { listing: Listing }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [qty, setQty] = useState('')
  const order = useMutation({
    mutationFn: () =>
      api<Order>('/market/orders/', { method: 'POST', body: { listing: listing.id, quantity: qty } }),
    onSuccess: (o) => navigate(`/orders/${o.id}`),
  })
  return (
    <div className="space-y-2 pt-2">
      <label className="block text-sm font-medium" htmlFor={`q-${listing.id}`}>{t('listings.orderQty')}</label>
      <div className="flex gap-2">
        <input
          id={`q-${listing.id}`} className="input" inputMode="decimal" value={qty}
          onChange={(e) => setQty(e.target.value)}
        />
        <button className="btn bg-kisanmandi" disabled={order.isPending || Number(qty) <= 0} onClick={() => order.mutate()}>
          {t('listings.placeOrder')}
        </button>
      </div>
      <ErrorList error={order.error} />
    </div>
  )
}

export function ListingsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const [crop, setCrop] = useState('')
  const [adding, setAdding] = useState(false)
  const isFarmer = user?.role === 'farmer'
  const isBuyer = user?.role === 'agri_buyer' || user?.role === 'industrial_buyer'

  const crops = useQuery({ queryKey: ['crops'], queryFn: () => api<Crop[]>('/market/crops/'), staleTime: Infinity })
  const listings = useQuery({
    queryKey: ['listings', page, crop],
    queryFn: () => api<Page<Listing>>(`/market/listings/?page=${page}${crop ? `&crop=${crop}` : ''}`),
    placeholderData: (prev) => prev,
  })
  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'publish' | 'close' }) =>
      api(`/market/listings/${id}/${action}/`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['listings'] }),
  })
  const rows = listings.data?.results ?? []

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-semibold">{isFarmer ? t('listings.mine') : t('listings.browse')}</h2>
        {isFarmer && !adding && (
          <button className="btn bg-kisanmandi" onClick={() => setAdding(true)}>{t('listings.add')}</button>
        )}
      </div>
      {adding && <ListingForm onDone={() => setAdding(false)} />}

      <div className="max-w-xs">
        <label className="block text-sm font-medium" htmlFor="crop-filter">{t('listings.crop')}</label>
        <select id="crop-filter" className="input" value={crop} onChange={(e) => { setCrop(e.target.value); setPage(1) }}>
          <option value="">{t('listings.allCrops')}</option>
          {(crops.data ?? []).map((c) => <option key={c.code} value={c.code}>{t(`crops.${c.code}`, c.name)}</option>)}
        </select>
      </div>

      {listings.isLoading && <p>{t('common.loading')}</p>}
      <ErrorList error={listings.error ?? act.error} />
      {listings.isSuccess && rows.length === 0 && <p className="text-muted">{t('listings.empty')}</p>}
      {rows.length > 0 && (
        <MapView
          points={rows.map((l) => {
            const [lat, lng] = toLatLng(l.location)
            return { id: l.id, lat, lng, label: t(`crops.${l.crop}`, l.crop) }
          })}
          zoom={8}
        />
      )}
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {rows.map((l) => (
          <li key={l.id} className="card space-y-1">
            <p className="font-semibold">
              {t(`crops.${l.crop}`, l.crop)} · {t('listings.gradeN', { g: l.grade })}
              <DemoBadge show={l.is_demo_data} />
            </p>
            <p className="text-sm">{t('listings.status.' + l.status)}</p>
            <p className="text-sm">{t('listings.availableQty', { qty: l.available_quantity, unit: l.unit })}</p>
            <p className="text-sm">{t('listings.pricePer', { price: l.price_per_unit, unit: l.unit })}</p>
            {!isFarmer && <p className="text-sm text-muted">{t('listings.farmer')}: {l.farmer_name}</p>}
            {isFarmer && l.status === 'draft' && (
              <button className="btn bg-kisanmandi" onClick={() => act.mutate({ id: l.id, action: 'publish' })}>
                {t('listings.publish')}
              </button>
            )}
            {isFarmer && l.status === 'open' && (
              <button className="btn btn-outline" onClick={() => act.mutate({ id: l.id, action: 'close' })}>
                {t('listings.close')}
              </button>
            )}
            {isBuyer && l.status === 'open' && Number(l.available_quantity) > 0 && <BuyBox listing={l} />}
          </li>
        ))}
      </ul>
      <Pager page={page} data={listings.data} onChange={setPage} />
    </div>
  )
}
