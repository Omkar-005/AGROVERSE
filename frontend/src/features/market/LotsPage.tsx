import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { MarketTabs } from '../../components/MarketTabs'
import { PageHeader } from '../../components/PageHeader'
import { Pager } from '../../components/Pager'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Stepper } from '../../components/ui/Controls'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import type { Page, Unit } from '../../lib/types'
import type { Crop, Listing, Lot, Order } from './types'
import { cropName, previewTotal, unitName } from './units'
import { money, qty as qtyFmt } from '../../lib/format'

function ContributeSheet({ lot, taken, onClose }: { lot: Lot; taken: Set<string>; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [listingId, setListingId] = useState('')
  const [qty, setQty] = useState('1')
  // The FPO API returns only listings of farmers who consented to this FPO.
  const listings = useQuery({
    queryKey: ['listings', 'for-lot', lot.crop],
    queryFn: () => api<Page<Listing>>(`/market/listings/?crop=${lot.crop}`),
  })
  const options = (listings.data?.results ?? []).filter(
    (l) => l.status === 'open' && l.unit === lot.unit && Number(l.available_quantity) > 0 && !taken.has(l.id),
  )
  const chosen = options.find((l) => l.id === listingId)
  const add = useMutation({
    mutationFn: () =>
      api(`/market/lots/${lot.id}/contribute/`, { method: 'POST', body: { listing: listingId, quantity: qty } }),
    onSuccess: () => {
      toast(t('lots.added'))
      onClose()
      return qc.invalidateQueries({ queryKey: ['lots'] })
    },
  })
  return (
    <Sheet open title={t('lots.addListing')} onClose={onClose}>
      <div className="space-y-4">
        <p className="rounded-[var(--radius-control)] bg-tint-info p-3">{t('lots.oneLotRule')}</p>
        {listings.isSuccess && options.length === 0 && (
          <EmptyState title={t('lots.noListings')} hint={t('lots.noListingsHint')} />
        )}
        {options.length > 0 && (
          <>
            <Field label={t('lots.pickListing')} htmlFor="lot-l">
              <select
                id="lot-l"
                className="input"
                value={listingId}
                onChange={(e) => {
                  setListingId(e.target.value)
                  setQty('1')
                }}
              >
                <option value="">—</option>
                {options.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.farmer_name} ·{' '}
                    {t('listings.availableQty', { qty: qtyFmt(l.available_quantity), unit: unitName(t, l.unit) })}
                  </option>
                ))}
              </select>
            </Field>
            {chosen && (
              <Field label={t('listings.quantity')} htmlFor="lot-q">
                <Stepper
                  id="lot-q"
                  value={qty}
                  onChange={setQty}
                  max={Number(chosen.available_quantity)}
                  unit={unitName(t, chosen.unit)}
                />
              </Field>
            )}
          </>
        )}
        <ErrorList error={add.error} />
        <Button
          variant="accent"
          icon="plus"
          block
          disabled={!chosen || Number(qty) <= 0}
          loading={add.isPending}
          onClick={() => add.mutate()}
        >
          {t('lots.add')}
        </Button>
      </div>
    </Sheet>
  )
}

function CreateLotSheet({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const crops = useQuery({ queryKey: ['crops'], queryFn: () => api<Crop[]>('/market/crops/'), staleTime: Infinity })
  const units = useQuery({ queryKey: ['units'], queryFn: () => api<Unit[]>('/units/'), staleTime: Infinity })
  const [v, setV] = useState({ crop: '', unit: 'quintal', title: '', price_per_unit: '' })
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setV({ ...v, [k]: e.target.value })
  const create = useMutation({
    mutationFn: () => api('/market/lots/', { method: 'POST', body: v }),
    onSuccess: () => {
      toast(t('lots.created'))
      onClose()
      return qc.invalidateQueries({ queryKey: ['lots'] })
    },
  })
  const valid = v.title.trim() !== '' && v.crop !== '' && v.price_per_unit !== '' && Number(v.price_per_unit) >= 0
  return (
    <Sheet open title={t('lots.create')} onClose={onClose}>
      <div className="space-y-4">
        <Field label={t('lots.lotTitle')} htmlFor="lc-t">
          <input id="lc-t" className="input" value={v.title} onChange={set('title')} />
        </Field>
        <Field label={t('listings.crop')} htmlFor="lc-c">
          <select id="lc-c" className="input" value={v.crop} onChange={set('crop')}>
            <option value="">—</option>
            {(crops.data ?? []).map((c) => (
              <option key={c.code} value={c.code}>
                {cropName(t, c.code)}
              </option>
            ))}
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('listings.unit')} htmlFor="lc-u">
            <select id="lc-u" className="input" value={v.unit} onChange={set('unit')}>
              {(units.data ?? [])
                .filter((u) => u.dimension === 'mass')
                .map((u) => (
                  <option key={u.code} value={u.code}>
                    {t(`units.${u.code}`, { defaultValue: u.name })}
                  </option>
                ))}
            </select>
          </Field>
          <Field label={t('listings.price')} htmlFor="lc-p">
            <input id="lc-p" className="input" inputMode="decimal" value={v.price_per_unit} onChange={set('price_per_unit')} />
          </Field>
        </div>
        <ErrorList error={create.error} />
        <Button variant="accent" icon="check" block disabled={!valid} loading={create.isPending} onClick={() => create.mutate()}>
          {t('common.save')}
        </Button>
      </div>
    </Sheet>
  )
}

function BuySheet({ lot, onClose }: { lot: Lot; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const buy = useMutation({
    mutationFn: () => api<Order>(`/market/lots/${lot.id}/buy/`, { method: 'POST' }),
    onSuccess: (o) => {
      toast(t('orders.placed'))
      void qc.invalidateQueries({ queryKey: ['orders'] })
      void qc.invalidateQueries({ queryKey: ['lots'] })
      onClose()
      navigate(`/orders/${o.id}`)
    },
  })
  return (
    <Sheet open title={t('lots.buy')} onClose={onClose}>
      <div className="space-y-4">
        <p>
          {t('lots.buyNote', { qty: qtyFmt(lot.total_quantity), unit: unitName(t, lot.unit), price: money(lot.price_per_unit) })}
        </p>
        <p className="flex justify-between rounded-[var(--radius-control)] bg-tint-warn p-3 text-lg font-bold text-soil">
          <span>{t('listings.estTotal')}</span>
          <span>₹{money(previewTotal(lot.total_quantity, lot.price_per_unit))}</span>
        </p>
        <ErrorList error={buy.error} />
        <Button variant="accent" icon="check" block loading={buy.isPending} onClick={() => buy.mutate()}>
          {t('listings.confirmOrder')}
        </Button>
      </div>
    </Sheet>
  )
}

const TONE = { open: 'ok', closed: 'neutral', ordered: 'info', cancelled: 'err' } as const

export function LotsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const [contributing, setContributing] = useState<Lot | null>(null)
  const [buying, setBuying] = useState<Lot | null>(null)
  const isFpo = user?.role === 'fpo'
  const isBuyer = user?.role === 'agri_buyer'
  const lots = useQuery({
    queryKey: ['lots', page],
    queryFn: () => api<Page<Lot>>(`/market/lots/?page=${page}`),
    placeholderData: (p) => p,
  })
  // A listing can be in only one open lot (DB-enforced); don't offer the ones already in one.
  const takenListings = new Set(
    (lots.data?.results ?? []).flatMap((l) => l.contributions.filter((c) => c.lot_open).map((c) => c.listing)),
  )
  const end = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'close' | 'cancel' }) =>
      api(`/market/lots/${id}/${action}/`, { method: 'POST' }),
    onSuccess: () => {
      toast(t('lots.updated'))
      return qc.invalidateQueries({ queryKey: ['lots'] })
    },
  })
  const rows = lots.data?.results ?? []
  return (
    <div className="space-y-4">
      <PageHeader
        title={t('lots.title')}
        thumbAction
        action={
          isFpo && (
            <Button variant="accent" icon="plus" onClick={() => setCreating(true)}>
              {t('lots.create')}
            </Button>
          )
        }
      />
      <MarketTabs />
      <p className="muted">{isFpo ? t('lots.explainFpo') : isBuyer ? t('lots.explainBuyer') : t('lots.explainFarmer')}</p>
      {lots.isLoading && <SkeletonCards />}
      {lots.isError && <ErrorState error={lots.error} onRetry={() => void lots.refetch()} />}
      {lots.isSuccess && rows.length === 0 && (
        <EmptyState title={t('lots.empty')} hint={isFpo ? t('lots.emptyHintFpo') : undefined} />
      )}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map((l) => (
          <Card as="li" key={l.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="text-xl">
                {l.title}
                <DemoBadge show={l.is_demo_data} />
              </h2>
              <StatusPill tone={TONE[l.status]}>{t('lots.status.' + l.status)}</StatusPill>
            </div>
            <p className="muted">
              {l.fpo_name} · {cropName(t, l.crop)}
            </p>
            <p className="text-2xl font-bold text-soil">
              {t('listings.pricePer', { price: money(l.price_per_unit), unit: unitName(t, l.unit) })}
            </p>
            <p className="font-semibold">{t('lots.total', { qty: qtyFmt(l.total_quantity), unit: unitName(t, l.unit) })}</p>
            <ul className="space-y-1">
              {l.contributions.map((c) => (
                <li key={c.id} className="flex justify-between gap-2 rounded-[var(--radius-control)] bg-cream px-3 py-2">
                  <span>{c.farmer_name}</span>
                  <span className="font-semibold">
                    {qtyFmt(c.quantity)} {unitName(t, l.unit)}
                  </span>
                </li>
              ))}
              {l.contributions.length === 0 && <li className="muted">{t('lots.noContributions')}</li>}
            </ul>
            {isFpo && l.status === 'open' && (
              <div className="grid gap-2">
                <Button variant="accent" icon="plus" onClick={() => setContributing(l)}>
                  {t('lots.addListing')}
                </Button>
                <div className="grid grid-cols-2 gap-2">
                  <Button variant="secondary" onClick={() => end.mutate({ id: l.id, action: 'close' })}>
                    {t('lots.close')}
                  </Button>
                  <Button
                    variant="secondary"
                    className="!border-chilli !text-chilli"
                    onClick={() => end.mutate({ id: l.id, action: 'cancel' })}
                  >
                    {t('lots.cancel')}
                  </Button>
                </div>
              </div>
            )}
            {isBuyer && l.status === 'open' && l.contributions.length > 0 && (
              <Button variant="accent" icon="receipt" block onClick={() => setBuying(l)}>
                {t('lots.buy')}
              </Button>
            )}
          </Card>
        ))}
      </ul>
      <ErrorList error={end.error} />
      <Pager page={page} data={lots.data} onChange={setPage} />
      {creating && <CreateLotSheet onClose={() => setCreating(false)} />}
      {contributing && <ContributeSheet lot={contributing} taken={takenListings} onClose={() => setContributing(null)} />}
      {buying && <BuySheet lot={buying} onClose={() => setBuying(null)} />}
    </div>
  )
}
