import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorList } from '../../components/ErrorList'
import { PageHeader } from '../../components/PageHeader'
import { PaymentSheet } from '../../components/PaymentSheet'
import { Pager } from '../../components/Pager'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { dateTime, money, qty } from '../../lib/format'
import type { Page } from '../../lib/types'
import { EquipmentTabs } from './EquipmentTabs'
import type { Booking } from './types'

const TONE = { requested: 'warn', confirmed: 'ok', completed: 'ok', rejected: 'neutral', cancelled: 'neutral' } as const

/** One card per booking (never a table). Buttons are exactly the transitions the server allows. */
export function BookingsPage() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [page, setPage] = useState(1)
  const [scope, setScope] = useState<'incoming' | 'mine'>('mine')
  const [paying, setPaying] = useState<Booking | null>(null)
  const list = useQuery({
    queryKey: ['bookings', scope, page],
    queryFn: () => api<Page<Booking>>(`/equipment/bookings/?scope=${scope}&page=${page}`),
    placeholderData: (prev) => prev,
  })
  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: string }) =>
      api(`/equipment/bookings/${id}/${action}/`, { method: 'POST' }),
    onSuccess: (_d, v) => {
      toast(t('equipment.done.' + v.action))
      return qc.invalidateQueries({ queryKey: ['bookings'] })
    },
  })
  const rows = list.data?.results ?? []

  return (
    <div className="space-y-4">
      <PageHeader title={t('equipment.title')} />
      <EquipmentTabs />
      <div role="radiogroup" aria-label={t('equipment.scope')} className="grid grid-cols-2 gap-2">
        {(['mine', 'incoming'] as const).map((s) => (
          <button
            key={s} type="button" role="radio" aria-checked={scope === s} onClick={() => { setScope(s); setPage(1) }}
            className={`rounded-[var(--radius-control)] border-2 px-3 font-semibold ${scope === s ? 'border-khetisadhan bg-khetisadhan text-white' : 'border-line bg-paper'}`}
          >
            {t('equipment.scopes.' + s)}
          </button>
        ))}
      </div>
      {list.isLoading && <SkeletonCards />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.isSuccess && rows.length === 0 && <EmptyState title={t('equipment.noBookings')} hint={t('equipment.noBookingsHint')} />}
      {act.error && <ErrorList error={act.error} />}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map((b) => (
          <Card as="li" key={b.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="text-xl">{b.resource_name}</h2>
              <StatusPill tone={TONE[b.status]}>{t('equipment.status.' + b.status)}</StatusPill>
            </div>
            <dl className="space-y-1.5">
              <Pair k={t('equipment.from')} v={dateTime(b.starts_at, i18n.language)} />
              <Pair k={t('equipment.to')} v={dateTime(b.ends_at, i18n.language)} />
              {b.quantity && <Pair k={t('equipment.quantity')} v={b.unit === 'head' ? t('equipment.heads', { n: qty(b.quantity) }) : `${money(b.quantity)} ${b.unit ?? ''}`} />}
              {b.total_price && <Pair k={t('equipment.total')} v={`₹${money(b.total_price)}`} />}
              <Pair k={scope === 'incoming' ? t('equipment.requester') : t('equipment.provider')} v={scope === 'incoming' ? b.requester_name : b.owner_name} />
            </dl>
            {b.billed_units !== null && b.billing_unit && (
              <p className="text-sm muted">{t('equipment.billedAs', { n: b.billed_units, unit: t('equipment.billingUnit.' + b.billing_unit, { count: b.billed_units }) })}</p>
            )}
            {(b.status === 'confirmed' || b.status === 'completed') && b.total_price && (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <StatusPill tone={b.payment_status === 'paid' ? 'ok' : b.payment_status === 'partial' ? 'warn' : 'neutral'} icon="rupee">
                  {t('payments.status.' + b.payment_status)}
                </StatusPill>
                {Number(b.amount_declared) > 0 && <span className="text-sm font-semibold">{t('payments.declaredOf', { paid: money(b.amount_declared), total: money(b.total_price) })}</span>}
              </div>
            )}
            {b.needs_reconfirmation && <StatusPill tone="err">{t('equipment.needsReconfirm')}</StatusPill>}
            {b.note && <p className="text-sm muted">{b.note}</p>}
            {/* Confirming actions first and full width; the destructive one sits last, below. */}
            <div className="grid gap-3">
              {scope === 'mine' && (b.status === 'confirmed' || b.status === 'completed') && Number(b.amount_remaining) > 0 && (
                <Button variant="secondary" icon="rupee" block onClick={() => setPaying(b)}>{t('payments.record')}</Button>
              )}
              {b.transitions.includes('reconfirm') && <Button variant="accent" icon="check" block onClick={() => act.mutate({ id: b.id, action: 'reconfirm' })}>{t('equipment.reconfirm')}</Button>}
              {b.transitions.includes('approve') && <Button variant="accent" icon="check" block loading={act.isPending && act.variables?.id === b.id} onClick={() => act.mutate({ id: b.id, action: 'approve' })}>{t('equipment.approve')}</Button>}
              {b.transitions.includes('complete') && <Button variant="accent" icon="check" block onClick={() => act.mutate({ id: b.id, action: 'complete' })}>{t('equipment.complete')}</Button>}
              {b.transitions.includes('reject') && <Button variant="secondary" className="!border-chilli !text-chilli" block onClick={() => act.mutate({ id: b.id, action: 'reject' })}>{t('equipment.reject')}</Button>}
              {b.transitions.includes('cancel') && !b.transitions.includes('reject') && <Button variant="secondary" className="!border-chilli !text-chilli" block onClick={() => act.mutate({ id: b.id, action: 'cancel' })}>{t('equipment.cancel')}</Button>}
            </div>
          </Card>
        ))}
      </ul>
      <Pager page={page} data={list.data} onChange={setPage} />
      {paying && (
        <PaymentSheet
          endpoint={`/equipment/bookings/${paying.id}/payments/`} remaining={paying.amount_remaining ?? '0'}
          invalidate={[['bookings']]} onClose={() => setPaying(null)}
        />
      )}
    </div>
  )
}

function Pair({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="muted">{k}</dt>
      <dd className="text-right font-semibold">{v}</dd>
    </div>
  )
}
