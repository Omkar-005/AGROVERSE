import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PageHeader } from '../../components/PageHeader'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { dateOnly, dateTime, qty } from '../../lib/format'
import type { Page } from '../../lib/types'
import { EquipmentTabs } from '../equipment/EquipmentTabs'
import type { Booking } from '../equipment/types'
import { cropName, unitName } from '../market/units'
import type { Plan } from './types'

function ChangeDateSheet({ plan, onClose }: { plan: Plan; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [date, setDate] = useState(plan.harvest_date ?? '')
  const [reason, setReason] = useState('')
  const change = useMutation({
    mutationFn: () => api<Plan & { flagged: unknown[] }>(`/plans/${plan.id}/change-harvest-date/`, { method: 'POST', body: { harvest_date: date, reason } }),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['plans'] })
      void qc.invalidateQueries({ queryKey: ['plan', plan.id] })
      toast(t('plans.dateChanged', { count: r.flagged.length }))
      onClose()
    },
  })
  return (
    <Sheet open title={t('plans.changeDate')} onClose={onClose}>
      <div className="space-y-4">
        <p className="rounded-[var(--radius-control)] bg-tint-warn p-3 font-semibold text-soil">{t('plans.changeWarning', { count: plan.bookings.filter((b) => b.status === 'requested' || b.status === 'confirmed').length })}</p>
        <Field label={t('plans.harvestDate')} htmlFor="c-date"><input id="c-date" type="date" className="input" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
        <Field label={t('plans.reason')} htmlFor="c-why"><input id="c-why" className="input" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <ErrorList error={change.error} />
        <Button variant="accent" icon="check" block disabled={!date || date === plan.harvest_date} loading={change.isPending} onClick={() => change.mutate()}>{t('plans.confirmChange')}</Button>
      </div>
    </Sheet>
  )
}

function AttachSheet({ plan, onClose }: { plan: Plan; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const attached = new Set(plan.bookings.map((b) => b.booking_id))
  const mine = useQuery({ queryKey: ['bookings', 'mine', 'attach'], queryFn: () => api<Page<Booking>>('/equipment/bookings/?scope=mine') })
  const attach = useMutation({
    mutationFn: (id: string) => api(`/plans/${plan.id}/bookings/`, { method: 'POST', body: { booking_id: id } }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['plan', plan.id] }); onClose() },
  })
  const rows = (mine.data?.results ?? []).filter((b) => ['requested', 'confirmed'].includes(b.status) && !attached.has(b.id))
  return (
    <Sheet open title={t('plans.attach')} onClose={onClose}>
      <div className="space-y-3">
        {mine.isSuccess && rows.length === 0 && <p className="muted">{t('plans.nothingToAttach')}</p>}
        {rows.map((b) => (
          <Card key={b.id} className="space-y-2">
            <p className="font-bold">{b.resource_name}</p>
            <p className="text-sm muted">{dateTime(b.starts_at, i18n.language)}</p>
            <Button variant="accent" block loading={attach.isPending && attach.variables === b.id} onClick={() => attach.mutate(b.id)}>{t('plans.attachThis')}</Button>
          </Card>
        ))}
        <ErrorList error={attach.error} />
      </div>
    </Sheet>
  )
}

export function PlanDetailPage() {
  const { id = '' } = useParams()
  const { t, i18n } = useTranslation()
  const [changing, setChanging] = useState(false)
  const [attaching, setAttaching] = useState(false)
  const q = useQuery({ queryKey: ['plan', id], queryFn: () => api<Plan>(`/plans/${id}/`) })
  const p = q.data
  return (
    <div className="space-y-4">
      <PageHeader title={t('equipment.title')} />
      <EquipmentTabs />
      {q.isLoading && <SkeletonCards />}
      {q.isError && <ErrorState error={q.error} onRetry={() => void q.refetch()} />}
      {p && (
        <>
          <Card className="space-y-2">
            <h2 className="text-xl">{p.name || cropName(t, p.crop)}</h2>
            <p className="text-2xl font-bold text-soil">{p.harvest_date ? dateOnly(p.harvest_date, i18n.language) : t('plans.noDate')}</p>
            {p.commitments.map((c) => (
              <p key={c.order_id} className="text-sm font-semibold">{t('plans.committed', { qty: qty(c.quantity), unit: unitName(t, c.unit) })}</p>
            ))}
          </Card>
          <h3 className="text-lg font-bold">{t('plans.bookings')}</h3>
          {p.bookings.length === 0 && <p className="muted">{t('plans.noBookings')}</p>}
          <ul className="grid gap-3 md:grid-cols-2">
            {p.bookings.map((b) => (
              <Card as="li" key={b.booking_id} className={`space-y-2 ${b.needs_reconfirmation ? 'border-2 border-chilli' : ''}`}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="font-bold">{b.resource_name}</p>
                  <StatusPill tone={b.status === 'confirmed' ? 'ok' : 'neutral'}>{t('equipment.status.' + b.status)}</StatusPill>
                </div>
                <p className="text-sm muted">{dateTime(b.starts_at, i18n.language)}</p>
                {b.needs_reconfirmation && <StatusPill tone="err">{t('plans.needsReconfirm')}</StatusPill>}
              </Card>
            ))}
          </ul>
          {p.suggested_machinery.length > 0 && (
            <>
              <h3 className="text-lg font-bold">{t('plans.suggested')}</h3>
              <ul className="space-y-2">
                {p.suggested_machinery.map((m) => (
                  <li key={m.resource_id} className="rounded-[var(--radius-control)] border border-line p-3 font-semibold">
                    {m.name}{m.distance_km !== null && <span className="muted"> · {t('equipment.kmAway', { km: m.distance_km })}</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
          <div className="grid gap-3">
            <Button variant="secondary" icon="plus" block onClick={() => setAttaching(true)}>{t('plans.attach')}</Button>
            <Button variant="accent" icon="calendar" block onClick={() => setChanging(true)}>{t('plans.changeDate')}</Button>
          </div>
          {changing && <ChangeDateSheet plan={p} onClose={() => setChanging(false)} />}
          {attaching && <AttachSheet plan={p} onClose={() => setAttaching(false)} />}
        </>
      )}
    </div>
  )
}
