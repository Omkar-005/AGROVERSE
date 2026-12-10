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
import { Button, LinkButton } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import type { Page } from '../../lib/types'
import type { Offer, Order } from './types'
import { cropName, unitName } from './units'
import { money, qty } from '../../lib/format'

function CounterSheet({ offer, onClose }: { offer: Offer; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const last = offer.revisions[offer.revisions.length - 1]
  const [qty, setQty] = useState(last.quantity)
  const [price, setPrice] = useState(last.price_per_unit)
  const [note, setNote] = useState('')
  const counter = useMutation({
    mutationFn: () =>
      api(`/market/offers/${offer.id}/counter/`, {
        method: 'POST',
        body: { quantity: qty, price_per_unit: price, note },
      }),
    onSuccess: () => {
      toast(t('offers.countered'))
      onClose()
      return qc.invalidateQueries({ queryKey: ['offers'] })
    },
  })
  return (
    <Sheet open title={t('offers.counter')} onClose={onClose}>
      <div className="space-y-4">
        <Field label={`${t('listings.quantity')} (${unitName(t, offer.unit)})`} htmlFor="c-qty">
          <input id="c-qty" className="input" inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)} />
        </Field>
        <Field label={t('offers.yourPrice')} htmlFor="c-price">
          <input id="c-price" className="input" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} />
        </Field>
        <Field label={`${t('offers.note')} (${t('common.optional')})`} htmlFor="c-note">
          <input id="c-note" className="input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <ErrorList error={counter.error} />
        <Button variant="accent" icon="swap" block loading={counter.isPending} onClick={() => counter.mutate()}>
          {t('offers.sendCounter')}
        </Button>
      </div>
    </Sheet>
  )
}

const TONE = { open: 'warn', accepted: 'ok', rejected: 'err', withdrawn: 'neutral' } as const

function OfferCard({ offer }: { offer: Offer }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const [countering, setCountering] = useState(false)
  const done = () => qc.invalidateQueries({ queryKey: ['offers'] })
  const accept = useMutation({
    mutationFn: () => api<Order>(`/market/offers/${offer.id}/accept/`, { method: 'POST' }),
    onSuccess: (o) => {
      toast(t('offers.accepted'))
      void qc.invalidateQueries({ queryKey: ['orders'] })
      void done()
      navigate(`/orders/${o.id}`)
    },
  })
  const close = useMutation({
    mutationFn: (outcome: 'reject' | 'withdraw') =>
      api(`/market/offers/${offer.id}/${outcome}/`, { method: 'POST' }),
    onSuccess: done,
  })
  const open = offer.status === 'open'
  // Strict alternation: only the side that did not make the latest proposal may accept or counter.
  const myTurn = open && offer.my_side !== null && offer.my_side === offer.whose_turn

  return (
    <Card as="li" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 className="text-xl">
          {cropName(t, offer.crop)}
          <DemoBadge show={offer.is_demo_data} />
        </h2>
        <StatusPill tone={TONE[offer.status]}>{t('offers.status.' + offer.status)}</StatusPill>
      </div>
      <p className="muted">
        {t('orders.buyer')}: {offer.buyer_name}
      </p>

      <ol className="space-y-2" aria-label={t('offers.history')}>
        {offer.revisions.map((r) => (
          <li
            key={r.round}
            className={`rounded-[var(--radius-control)] p-3 ${r.by === 'buyer' ? 'bg-tint-info' : 'bg-tint-warn'}`}
          >
            <p className="text-sm font-semibold">
              {t('offers.round', { n: r.round })} · {t('offers.by.' + r.by)}
            </p>
            <p className="text-lg font-bold">
              {qty(r.quantity)} {unitName(t, offer.unit)} × ₹{money(r.price_per_unit)}/{unitName(t, offer.unit)}
            </p>
            {r.note && <p className="text-sm">{r.note}</p>}
          </li>
        ))}
      </ol>

      {open && (
        <p
          className={`rounded-[var(--radius-control)] p-3 font-semibold ${myTurn ? 'bg-wheat text-ink' : 'bg-cream muted'}`}
        >
          {myTurn
            ? t('offers.yourTurn')
            : offer.my_side
              ? t('offers.waiting', { who: t('offers.by.' + offer.whose_turn) })
              : t('offers.watching')}
        </p>
      )}
      {myTurn && (
        <div className="grid gap-2 sm:grid-cols-2">
          <Button variant="accent" icon="check" loading={accept.isPending} onClick={() => accept.mutate()}>
            {t('offers.accept')}
          </Button>
          <Button variant="secondary" icon="swap" onClick={() => setCountering(true)}>
            {t('offers.counter')}
          </Button>
        </div>
      )}
      {open && offer.my_side && (
        <div className="grid gap-2 sm:grid-cols-2">
          {offer.my_side === 'buyer' && (
            <Button variant="secondary" loading={close.isPending} onClick={() => close.mutate('withdraw')}>
              {t('offers.withdraw')}
            </Button>
          )}
          {/* Withdraw is the offerer's (buyer's) action; Decline is the recipient's (seller's). */}
          {myTurn && offer.my_side === 'seller' && (
            <Button
              variant="secondary"
              className="!border-chilli !text-chilli"
              loading={close.isPending}
              onClick={() => close.mutate('reject')}
            >
              {t('offers.reject')}
            </Button>
          )}
        </div>
      )}
      <ErrorList error={accept.error ?? close.error} />
      {countering && <CounterSheet offer={offer} onClose={() => setCountering(false)} />}
    </Card>
  )
}

export function OffersPage() {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const offers = useQuery({
    queryKey: ['offers', page],
    queryFn: () => api<Page<Offer>>(`/market/offers/?page=${page}`),
    placeholderData: (prev) => prev,
  })
  const rows = offers.data?.results ?? []
  return (
    <div className="space-y-4">
      <PageHeader title={t('offers.title')} />
      <MarketTabs />
      <p className="muted">{t('offers.explain')}</p>
      {offers.isLoading && <SkeletonCards />}
      {offers.isError && <ErrorState error={offers.error} onRetry={() => void offers.refetch()} />}
      {offers.isSuccess && rows.length === 0 && (
        <EmptyState
          title={t('offers.empty')}
          hint={t('offers.emptyHint')}
          action={
            <LinkButton to="/listings" variant="secondary" icon="store">
              {t('home.browse')}
            </LinkButton>
          }
        />
      )}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map((o) => (
          <OfferCard key={o.id} offer={o} />
        ))}
      </ul>
      <Pager page={page} data={offers.data} onChange={setPage} />
    </div>
  )
}
