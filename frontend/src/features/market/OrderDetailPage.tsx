import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PageHeader } from '../../components/PageHeader'
import { Button, LinkButton } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Icon } from '../../components/ui/Icon'
import { Sheet } from '../../components/ui/Sheet'
import { Skeleton, SkeletonCards } from '../../components/ui/Skeleton'
import { ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { ORDER_TONE, OrderStatus } from './OrderCard'
import type { Order, Payment, Transition } from './types'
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

function PaymentSheet({ order, open, onClose }: { order: Order; open: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const remaining = Number(order.amount_remaining)
  const [amount, setAmount] = useState(remaining > 0 ? remaining.toFixed(2) : '')
  const [method, setMethod] = useState<'upi' | 'cash' | 'bank'>('upi')
  const [ref, setRef] = useState('')
  const pay = useMutation({
    mutationFn: () =>
      api<Payment>(`/market/orders/${order.id}/payments/`, { method: 'POST', body: { amount, method, upi_reference: ref } }),
    onSuccess: () => {
      toast(t('payments.recorded'))
      onClose()
      return qc.invalidateQueries({ queryKey: ['order', order.id] })
    },
  })
  return (
    <Sheet open={open} title={t('payments.record')} onClose={onClose}>
      <div className="space-y-4">
        <p className="rounded-[var(--radius-control)] bg-tint-info p-3">{t('payments.manualNote')}</p>
        <Field label={t('payments.amount')} hint={t('payments.remaining', { amount: money(remaining.toFixed(2)) })} htmlFor="p-amt">
          <input id="p-amt" className="input" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </Field>
        <Field label={t('payments.method')} htmlFor="p-method">
          <select id="p-method" className="input" value={method} onChange={(e) => setMethod(e.target.value as typeof method)}>
            {(['upi', 'cash', 'bank'] as const).map((m) => <option key={m} value={m}>{t('payments.methods.' + m)}</option>)}
          </select>
        </Field>
        {method === 'upi' && (
          <Field label={t('payments.upiRef')} htmlFor="p-ref">
            <input id="p-ref" className="input" value={ref} onChange={(e) => setRef(e.target.value)} />
          </Field>
        )}
        <ErrorList error={pay.error} />
        <Button variant="accent" icon="rupee" block loading={pay.isPending} disabled={Number(amount) <= 0} onClick={() => pay.mutate()}>
          {t('payments.save')}
        </Button>
      </div>
    </Sheet>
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
  const order = useQuery({ queryKey: ['order', id], queryFn: () => api<Order>(`/market/orders/${id}/`) })
  const act = useMutation({
    mutationFn: (tr: Transition) =>
      api<Order>(`/market/orders/${id}/${tr.action}/`, {
        method: 'POST',
        body: tr.action === 'dispatch' ? { transporter, vehicle_number: vehicle } : undefined,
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
  const o = order.data
  if (order.isLoading) return <><Skeleton className="h-10 w-1/2" /><SkeletonCards count={2} /></>
  if (!o) return <ErrorState error={order.error} onRetry={() => void order.refetch()} />

  const isBuyer = user?.role === 'agri_buyer'
  const isSeller = user?.role === 'farmer' || user?.role === 'fpo'
  const primary = o.transitions.find((x) => x.action !== 'cancel')
  const cancel = o.transitions.find((x) => x.action === 'cancel')
  const canPay = isBuyer && o.status !== 'pending' && o.status !== 'cancelled' && Number(o.amount_remaining) > 0

  return (
    <div className="space-y-5">
      <PageHeader title={t('orders.detail')} action={<OrderStatus status={o.status} />} />
      <Card as="section"><StateTimeline order={o} /></Card>

      {(primary || cancel) && (
        <Card as="section" className="space-y-3">
          {primary?.action === 'dispatch' && (
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t('orders.transporter')} htmlFor="o-tr"><input id="o-tr" className="input" value={transporter} onChange={(e) => setTransporter(e.target.value)} /></Field>
              <Field label={t('orders.vehicle')} htmlFor="o-vh"><input id="o-vh" className="input" value={vehicle} onChange={(e) => setVehicle(e.target.value)} /></Field>
            </div>
          )}
          {primary && (
            <Button variant="accent" icon="check" block loading={act.isPending} onClick={() => act.mutate(primary)}>
              {t('orders.action.' + primary.action)}
            </Button>
          )}
          {cancel && (
            <Button variant="secondary" className="!border-chilli !text-chilli" block disabled={act.isPending} onClick={() => act.mutate(cancel)}>
              {t('orders.action.cancel')}
            </Button>
          )}
          <ErrorList error={act.error} />
        </Card>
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
              <p className="font-bold">₹{money(p.amount)} · {t('payments.methods.' + p.method)}</p>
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
        {canPay && <Button variant="accent" icon="rupee" block onClick={() => setPaying(true)}>{t('payments.record')}</Button>}
      </Card>
      {paying && <PaymentSheet order={o} open onClose={() => setPaying(false)} />}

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
      <LinkButton to="/orders" variant="ghost" icon="back">{t('orders.title')}</LinkButton>
    </div>
  )
}
