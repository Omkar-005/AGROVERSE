import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { Button } from '../../components/ui/Button'
import { Stepper } from '../../components/ui/Controls'
import { Sheet } from '../../components/ui/Sheet'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import type { Listing, Offer, Order } from './types'
import { cropName, previewTotal, unitName } from './units'
import { money, qty as qtyFmt } from '../../lib/format'

/** Quantity stepper + total preview + one clear confirm. The server recomputes the total. */
export function OrderSheet({ listing, onClose }: { listing: Listing | null; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const [qty, setQty] = useState('1')
  const order = useMutation({
    mutationFn: () => api<Order>('/market/orders/', { method: 'POST', body: { listing: listing!.id, quantity: qty } }),
    onSuccess: (o) => {
      void qc.invalidateQueries({ queryKey: ['orders'] })
      toast(t('orders.placed'))
      onClose()
      navigate(`/orders/${o.id}`)
    },
  })
  if (!listing) return null
  const max = Number(listing.available_quantity)
  const valid = Number(qty) > 0 && Number(qty) <= max
  return (
    <Sheet open title={t('listings.placeOrder')} onClose={onClose}>
      <div className="space-y-4">
        <p className="text-lg font-bold">{cropName(t, listing.crop)} · {t('listings.pricePer', { price: money(listing.price_per_unit), unit: unitName(t, listing.unit) })}</p>
        <Field label={t('listings.orderQty')} hint={t('listings.availableQty', { qty: qtyFmt(listing.available_quantity), unit: unitName(t, listing.unit) })} htmlFor="o-qty">
          <Stepper id="o-qty" value={qty} onChange={setQty} max={max} unit={unitName(t, listing.unit)} />
        </Field>
        <p className="flex items-center justify-between rounded-[var(--radius-control)] bg-tint-warn p-3 text-lg font-bold text-soil">
          <span>{t('listings.estTotal')}</span><span>₹{money(previewTotal(qty, listing.price_per_unit))}</span>
        </p>
        <ErrorList error={order.error} />
        <Button variant="accent" icon="check" block disabled={!valid} loading={order.isPending} onClick={() => order.mutate()}>
          {t('listings.confirmOrder')}
        </Button>
      </div>
    </Sheet>
  )
}

/** Opening offer: the buyer proposes quantity and price; the seller responds on the Offers tab. */
export function OfferSheet({ listing, onClose }: { listing: Listing | null; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const [qty, setQty] = useState('1')
  const [price, setPrice] = useState('')
  const [note, setNote] = useState('')
  const offer = useMutation({
    mutationFn: () =>
      api<Offer>('/market/offers/', { method: 'POST', body: { listing: listing!.id, quantity: qty, price_per_unit: price, note } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['offers'] })
      toast(t('offers.sent'))
      onClose()
      navigate('/offers')
    },
  })
  if (!listing) return null
  const valid = Number(qty) > 0 && Number(qty) <= Number(listing.available_quantity) && price.trim() !== '' && Number(price) >= 0
  return (
    <Sheet open title={t('offers.make')} onClose={onClose}>
      <div className="space-y-4">
        <p className="muted">{t('offers.askingPrice', { price: money(listing.price_per_unit), unit: unitName(t, listing.unit) })}</p>
        <Field label={t('listings.orderQty')} htmlFor="of-qty">
          <Stepper id="of-qty" value={qty} onChange={setQty} max={Number(listing.available_quantity)} unit={unitName(t, listing.unit)} />
        </Field>
        <Field label={t('offers.yourPrice')} htmlFor="of-price">
          <input id="of-price" className="input" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} />
        </Field>
        <Field label={`${t('offers.note')} (${t('common.optional')})`} htmlFor="of-note">
          <input id="of-note" className="input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <ErrorList error={offer.error} />
        <Button variant="accent" icon="swap" block disabled={!valid} loading={offer.isPending} onClick={() => offer.mutate()}>
          {t('offers.send')}
        </Button>
      </div>
    </Sheet>
  )
}
