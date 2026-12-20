import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { PaymentSheet } from '../../components/PaymentSheet'
import { ConfirmOrderSheet } from './ConfirmOrderSheet'
import { Field } from '../../components/Field'
import { PageHeader } from '../../components/PageHeader'
import { Button, LinkButton } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Icon } from '../../components/ui/Icon'
import { Skeleton, SkeletonCards } from '../../components/ui/Skeleton'
import { ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { ORDER_TONE, OrderStatus } from './OrderCard'
import type { Order, Transition } from './types'
import { cropName, unitName } from './units'
import { dateTime, money, qty } from '../../lib/format'

/** Vertical timeline. Steps come from the server (`main_path`); times from the event log. */
export function StateTimeline({ order }: { order: Order }) {
  const { t, i18n } = useTranslation()
  const { main_path: path, status, events } = order
  const cancelled = status === 'cancelled'
  const at = path.indexOf(status)
  const when = (s: string) => {
    const e = [...events].reverse().find((x) => x.to_status === s)
    return e ? dateTime(e.created_at, i18n.language) : null
  }
  const steps = cancelled ? [...path.slice(0, 1), 'cancelled'] : path
  return (
    <ol className="space-y-0" aria-label={t('orders.timeline')}>
      {steps.map((s, i) => {
        const done = cancelled ? s !== 'cancelled' : at > i
        const current = s === status
        const icon = ORDER_TONE[s]?.icon ?? 'check'
        const last = i === steps.length - 1
        return (
          <li key={s} aria-current={current ? 'step' : undefined} className="relative flex gap-4 pb-6 last:pb-0">
            {!last && <span className={`absolute left-[19px] top-10 h-[calc(100%-2.5rem)] w-1 rounded ${done ? 'bg-field' : 'bg-line'}`} aria-hidden="true" />}
            <span
              className={`z-10 flex h-10 w-10 shrink-0 items-center justify-center rounded-full border-2 ${
                s === 'cancelled' ? 'border-chilli bg-chilli text-white'
                : current ? 'border-wheat bg-wheat text-ink ring-4 ring-tint-warn'
                : done ? 'border-field bg-field text-white' : 'border-line bg-paper text-muted'
              }`}
            >
              <Icon name={done ? 'check' : icon} size={20} />
            </span>
            <div className="min-w-0 pt-1">
              <p className={`text-lg ${current ? 'font-bold' : 'font-semibold'} ${!current && !done ? 'muted' : ''}`}>
                {t('orders.statusName.' + s)}
                {current && <span className="ml-2 align-middle"><StatusPill tone="warn" icon="clock">{t('orders.now')}</StatusPill></span>}
              </p>
              {when(s) && <p className="text-sm muted">{when(s)}</p>}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

export function OrderDetailPage() {
  const { id } = useParams()
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const [transporter, setTransporter] = useState('')
  const [vehicle, setVehicle] = useState('')
  const [paying, setPaying] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const order = useQuery({ queryKey: ['order', id], queryFn: () => api<Order>(`/market/orders/${id}/`) })
  const act = useMutation({
    mutationFn: (tr: Transition) =>
      api<Order>(`/market/orders/${id}/${tr.action}/`, {
        method: 'POST',
        body: tr.action === 'dispatch' ? { transporter: transporter.trim(), vehicle_number: vehicle.trim() } : undefined,
      }),
    onSuccess: (o) => {
      qc.setQueryData(['order', id], o)
      toast(t('orders.updated'))
      void qc.invalidateQueries({ queryKey: ['orders'] })
    },
  })
  const ack = useMutation({
    mutationFn: (pid: string) => api(`/market/payments/${pid}/acknowledge/`, { method: 'POST' }),
    onSuccess: () => {
      toast(t('payments.acknowledged'))
      return qc.invalidateQueries({ queryKey: ['order', id] })
    },
  })
  const advanceDone = useMutation({
    mutationFn: () => api<Order>(`/market/orders/${id}/advance-received/`, { method: 'POST' }),
    onSuccess: (o) => {
      qc.setQueryData(['order', id], o)
      toast(t('orders.advance.markedToast'))
    },
  })
  const o = order.data
  if (order.isLoading) return <><Skeleton className="h-10 w-1/2" /><SkeletonCards count={2} /></>
  if (!o) return <ErrorState error={order.error} onRetry={() => void order.refetch()} />

  const isBuyer = user?.role === 'agri_buyer'
  const isSeller = user?.role === 'farmer' || user?.role === 'fpo'
  const primary = o.transitions.find((x) => x.action !== 'cancel')
  const dispatchIncomplete = primary?.action === 'dispatch' && (!transporter.trim() || !vehicle.trim())
  const cancel = o.transitions.find((x) => x.action === 'cancel')
  const canAdvanceReceived =
    user?.role === 'farmer' && Number(o.advance_amount) > 0 && !o.advance_received_at &&
    ['confirmed', 'dispatched', 'delivered', 'completed'].includes(o.status)
  const canPay = isBuyer && o.status !== 'pending' && o.status !== 'cancelled' && Number(o.amount_remaining) > 0

  return (
    <div className="space-y-5 pb-48 md:pb-0">
      <PageHeader title={t('orders.detail')} action={<OrderStatus status={o.status} />} />
      <Card as="section"><StateTimeline order={o} /></Card>

      {primary?.action === 'dispatch' && (
        <Card as="section" className="grid gap-3 sm:grid-cols-2">
          <Field label={t('orders.transporter')} htmlFor="o-tr"><input id="o-tr" className="input" required value={transporter} onChange={(e) => setTransporter(e.target.value)} /></Field>
          <Field label={t('orders.vehicle')} htmlFor="o-vh"><input id="o-vh" className="input" required value={vehicle} onChange={(e) => setVehicle(e.target.value)} /></Field>
        </Card>
      )}

      {/* Confirming actions live in thumb reach: floating above the bottom tabs on a phone, in the
          page flow on desktop. Cancel is a destructive action and sits at the end of the page. */}
      {(primary || canAdvanceReceived || canPay) && (
        <div
          data-testid="order-thumb-actions"
          className="fixed inset-x-3 bottom-[calc(72px+env(safe-area-inset-bottom))] z-[500] space-y-2 rounded-2xl bg-cream p-2 shadow-xl md:static md:inset-auto md:z-auto md:bg-transparent md:p-0 md:shadow-none"
        >
          {dispatchIncomplete && <p className="rounded-[var(--radius-control)] bg-cream p-2 text-center text-sm font-semibold shadow" data-testid="dispatch-needs">{t('orders.dispatchNeeds')}</p>}
          <ErrorList error={act.error} />
          <ErrorList error={advanceDone.error} />
          {primary && (
            <Button variant="accent" icon="check" block loading={act.isPending} disabled={dispatchIncomplete}
              onClick={() => (primary.action === 'confirm' ? setConfirming(true) : act.mutate(primary))}>
              {t('orders.action.' + primary.action)}
            </Button>
          )}
          {canAdvanceReceived && (
            <Button variant={primary ? 'secondary' : 'accent'} icon="check" block loading={advanceDone.isPending} onClick={() => advanceDone.mutate()}>
              {t('orders.advance.markReceived')}
            </Button>
          )}
          {canPay && (
            <Button variant={primary || canAdvanceReceived ? 'secondary' : 'accent'} icon="rupee" block onClick={() => setPaying(true)}>
              {t('payments.record')}
            </Button>
          )}
        </div>
      )}

      <Card as="section" className="space-y-2">
        <h2 className="text-xl text-soil">{t('orders.lines')}</h2>
        {o.lines.map((l) => (
          <div key={l.id} className="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-line pb-2 last:border-0">
            <div>
              <p className="font-bold">{cropName(t, l.crop)}</p>
              <p className="text-sm muted">{qty(l.quantity)} {unitName(t, l.unit)} × ₹{money(l.price_per_unit)} · {l.farmer_name}</p>
            </div>
            <p className="font-bold">₹{money(l.line_total)}</p>
          </div>
        ))}
        <p className="flex justify-between pt-1 text-xl font-bold text-field"><span>{t('orders.total')}</span><span>₹{money(o.total_amount)}</span></p>
      </Card>

      {confirming && (
        <ConfirmOrderSheet order={o} hasPhone={!!o.seller_contact_phone} onClose={() => setConfirming(false)} />
      )}

      {Number(o.advance_amount) > 0 && (
        <Card as="section" className="space-y-3" data-testid="advance-card">
          <h2 className="text-xl text-soil">{t('orders.advance.title')}</h2>
          <p className="text-lg font-bold text-field">
            {isBuyer
              ? t('orders.advance.pay', { amount: money(o.advance_amount), percent: o.advance_percent, total: money(o.total_amount) })
              : t('orders.advance.line', { amount: money(o.advance_amount), percent: o.advance_percent, total: money(o.total_amount) })}
          </p>
          {o.advance_received_at ? (
            <StatusPill tone="ok" icon="check">{t('orders.advance.received')}</StatusPill>
          ) : isBuyer ? (
            <StatusPill tone="warn" icon="clock">{t('orders.advance.waiting')}</StatusPill>
          ) : null}
          {isBuyer && (
            o.seller_contact_phone ? (
              <a className="btn btn-accent flex min-h-11 w-full items-center justify-center gap-2" href={`tel:+91${o.seller_contact_phone}`}>
                <Icon name="phone" size={20} />
                {t('orders.advance.call', { phone: o.seller_contact_phone })}
              </a>
            ) : (
              <p className="muted">{t('orders.advance.noPhone')}</p>
            )
          )}
        </Card>
      )}

      <Card as="section" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xl text-soil">{t('payments.title')}</h2>
          <StatusPill tone={o.payment_status === 'paid' ? 'ok' : o.payment_status === 'partial' ? 'warn' : 'neutral'} icon="rupee">
            {t('payments.status.' + o.payment_status)}
          </StatusPill>
        </div>
        <p className="muted">{t('payments.manualNote')}</p>
        {o.payments.map((p) => (
          <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-control)] bg-cream p-3">
            <div>
              <p className="font-bold">
                ₹{money(p.amount)} · {p.is_advance ? t('payments.advanceEntry') : t('payments.methods.' + p.method)}
              </p>
              {p.upi_reference && <p className="text-sm muted">{t('payments.upiRef')}: {p.upi_reference}</p>}
            </div>
            {p.acknowledged_at ? (
              <StatusPill tone="ok">{t('payments.received')}</StatusPill>
            ) : isSeller ? (
              <Button variant="secondary" icon="check" loading={ack.isPending} onClick={() => ack.mutate(p.id)}>{t('payments.markReceived')}</Button>
            ) : (
              <StatusPill tone="warn">{t('payments.awaiting')}</StatusPill>
            )}
          </div>
        ))}
        {o.payments.length > 0 && Number(o.amount_remaining) > 0 && (
          <p className="font-semibold text-soil">{t('payments.remaining', { amount: money(o.amount_remaining) })}</p>
        )}
        <ErrorList error={ack.error} />
      </Card>
      {paying && (
        <PaymentSheet
          endpoint={`/market/orders/${o.id}/payments/`} remaining={o.amount_remaining}
          invalidate={[['order', o.id]]} onClose={() => setPaying(false)}
          advancePending={Number(o.advance_amount) > 0 && !o.advance_received_at ? o.advance_amount : undefined}
        />
      )}

      {o.delivery && (o.delivery.transporter || o.delivery.vehicle_number) && (
        <Card as="section" className="space-y-1">
          <h2 className="flex items-center gap-2 text-xl text-soil"><Icon name="truck" />{t('orders.delivery')}</h2>
          <p>{o.delivery.transporter} {o.delivery.vehicle_number && `· ${o.delivery.vehicle_number}`}</p>
        </Card>
      )}

      <Card as="section" className="space-y-1">
        <h2 className="text-xl text-soil">{t('orders.history')}</h2>
        {o.events.map((e, i) => (
          <p key={i} className="text-sm">
            {dateTime(e.created_at, i18n.language)} · {t('orders.action.' + e.action)} · {e.actor_name}
          </p>
        ))}
      </Card>
      {cancel && (
        <Card as="section" className="space-y-2" data-testid="order-cancel">
          <Button variant="secondary" className="!border-chilli !text-chilli" block disabled={act.isPending} onClick={() => act.mutate(cancel)}>
            {t('orders.action.cancel')}
          </Button>
        </Card>
      )}
      <LinkButton to="/orders" variant="ghost" icon="back">{t('orders.title')}</LinkButton>
    </div>
  )
}
