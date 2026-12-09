import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { api } from '../../lib/api'
import type { Order, Transition } from './types'

/** The steps come from the server (`main_path`); the buttons are exactly `transitions`. */
export function StateTimeline({ path, status }: { path: string[]; status: string }) {
  const { t } = useTranslation()
  const cancelled = status === 'cancelled'
  const at = path.indexOf(status)
  return (
    <ol className="flex flex-wrap gap-2" aria-label={t('orders.timeline')}>
      {path.map((s, i) => {
        const done = !cancelled && at >= i
        return (
          <li
            key={s}
            aria-current={s === status ? 'step' : undefined}
            className={`rounded-full border px-3 py-1 text-sm ${
              done ? 'border-kisanmandi bg-kisanmandi text-white' : 'border-line text-muted'
            }`}
          >
            {t('orders.statusName.' + s)}
          </li>
        )
      })}
      {cancelled && (
        <li aria-current="step" className="rounded-full border border-red-700 px-3 py-1 text-sm text-red-700">
          {t('orders.statusName.cancelled')}
        </li>
      )}
    </ol>
  )
}

export function OrderDetailPage() {
  const { id } = useParams()
  const { t } = useTranslation()
  const qc = useQueryClient()
  const [transporter, setTransporter] = useState('')
  const [vehicle, setVehicle] = useState('')
  const order = useQuery({ queryKey: ['order', id], queryFn: () => api<Order>(`/market/orders/${id}/`) })
  const act = useMutation({
    mutationFn: (tr: Transition) =>
      api<Order>(`/market/orders/${id}/${tr.action}/`, {
        method: 'POST',
        body: tr.action === 'dispatch' ? { transporter, vehicle_number: vehicle } : undefined,
      }),
    onSuccess: (o) => {
      qc.setQueryData(['order', id], o)
      void qc.invalidateQueries({ queryKey: ['orders'] })
    },
  })
  const o = order.data
  if (order.isLoading) return <p>{t('common.loading')}</p>
  if (!o) return <ErrorList error={order.error} />

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">{t('orders.detail')}</h2>
      <StateTimeline path={o.main_path} status={o.status} />
      <section className="card space-y-1">
        <h3 className="font-semibold">{t('orders.lines')}</h3>
        {o.lines.map((l) => (
          <p key={l.id} className="text-sm">
            {t(`crops.${l.crop}`, l.crop)} · {l.quantity} {l.unit} × ₹{l.price_per_unit} = ₹{l.line_total}
            <span className="text-muted"> ({l.farmer_name})</span>
          </p>
        ))}
        <p className="font-semibold">{t('orders.total')}: ₹{o.total_amount}</p>
        <p className="text-sm">{t('orders.paymentStatus.' + o.payment_status)}</p>
      </section>

      {o.transitions.some((x) => x.action === 'dispatch') && (
        <section className="card grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="block text-sm font-medium" htmlFor="o-tr">{t('orders.transporter')}</label>
            <input id="o-tr" className="input" value={transporter} onChange={(e) => setTransporter(e.target.value)} />
          </div>
          <div>
            <label className="block text-sm font-medium" htmlFor="o-vh">{t('orders.vehicle')}</label>
            <input id="o-vh" className="input" value={vehicle} onChange={(e) => setVehicle(e.target.value)} />
          </div>
        </section>
      )}
      <div className="flex flex-wrap gap-2">
        {o.transitions.map((tr) => (
          <button
            key={tr.action}
            className={`btn ${tr.action === 'cancel' ? 'btn-outline text-red-700' : 'bg-kisanmandi'}`}
            disabled={act.isPending}
            onClick={() => act.mutate(tr)}
          >
            {t('orders.action.' + tr.action)}
          </button>
        ))}
      </div>
      <ErrorList error={act.error} />

      <section className="card space-y-1">
        <h3 className="font-semibold">{t('orders.history')}</h3>
        {o.events.map((e, i) => (
          <p key={i} className="text-sm">
            {new Date(e.created_at).toLocaleString()} · {t('orders.action.' + e.action)} · {e.actor_name}
          </p>
        ))}
      </section>
    </div>
  )
}
