import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { Button } from '../../components/ui/Button'
import { Sheet } from '../../components/ui/Sheet'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useDraft } from '../../lib/draft'
import { dateTime, fromLocalInput, money, qty } from '../../lib/format'
import type { Booking, Quote, Resource } from './types'

const EMPTY = { start: '', end: '', quantity: '', note: '' }

/** Two steps on a phone: when (and how much), then review and send. One thumb, one action each. */
export function BookingSheet({ resource, onClose }: { resource: Resource | null; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const toast = useToast()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [step, setStep] = useState<1 | 2>(1)
  const [draft, setDraft, clearDraft] = useDraft(`booking.${resource?.id ?? 'none'}`, EMPTY)
  const key = useRef(crypto.randomUUID())
  const [touched, setTouched] = useState(false)
  const send = useMutation({
    mutationFn: () =>
      api<Booking>('/equipment/bookings/', {
        method: 'POST',
        idempotencyKey: key.current, // a dropped connection can resend this safely
        body: {
          resource: resource!.id,
          starts_at: fromLocalInput(draft.start),
          ends_at: fromLocalInput(draft.end),
          ...(resource!.category_kind !== 'machinery' ? { quantity: draft.quantity } : {}),
          note: draft.note,
        },
      }),
    onSuccess: () => {
      clearDraft()
      key.current = crypto.randomUUID()
      void qc.invalidateQueries({ queryKey: ['bookings'] })
      toast(t('equipment.requested'))
      onClose()
      navigate('/equipment/bookings')
    },
  })
  // The server prices the booking and says how it rounded; the sheet only displays that.
  const quote = useQuery({
    queryKey: ['quote', resource?.id, draft.start, draft.end, draft.quantity],
    enabled: step === 2 && !!resource && resource.category_kind !== 'storage' && !!draft.start && !!draft.end,
    queryFn: () =>
      api<Quote>(`/equipment/resources/${resource!.id}/quote/`, {
        method: 'POST',
        body: {
          starts_at: fromLocalInput(draft.start),
          ends_at: fromLocalInput(draft.end),
          ...(resource!.category_kind === 'labour' ? { quantity: draft.quantity } : {}),
        },
      }),
  })
  if (!resource) return null
  const storage = resource.category_kind !== 'machinery' // storage and crews both book a quantity
  const crew = resource.category_kind === 'labour'
  const timesOk = draft.start !== '' && draft.end !== '' && new Date(draft.end) > new Date(draft.start)
  const qtyOk = !storage || Number(draft.quantity) > 0
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) => setDraft({ ...draft, [k]: e.target.value })
  const unit = resource.capacity_unit ?? ''

  return (
    <Sheet open title={t('equipment.requestBooking')} onClose={onClose}>
      <div className="space-y-4">
        <p className="text-lg font-bold">{resource.name}</p>
        {step === 1 ? (
          <>
            <Field label={t('equipment.from')} htmlFor="b-from" error={touched && !draft.start ? 'equipment.needTime' : undefined}>
              <input id="b-from" type="datetime-local" className="input" value={draft.start} onChange={set('start')} />
            </Field>
            <Field label={t('equipment.to')} htmlFor="b-to" error={touched && draft.start && !timesOk ? 'equipment.endAfterStart' : undefined}>
              <input id="b-to" type="datetime-local" className="input" value={draft.end} onChange={set('end')} />
            </Field>
            {storage && (
              <Field
                label={crew ? t('equipment.howManyHeads') : t('equipment.howMuch', { unit })} htmlFor="b-qty"
                hint={crew ? t('equipment.crewHint', { n: qty(resource.capacity_quantity ?? '0') }) : t('equipment.capacityHint', { cap: resource.capacity_quantity, unit })}
              >
                <input id="b-qty" className="input" inputMode={crew ? 'numeric' : 'decimal'} value={draft.quantity} onChange={set('quantity')} />
              </Field>
            )}
            <Button variant="accent" icon="chevron" block onClick={() => (timesOk && qtyOk ? setStep(2) : setTouched(true))}>
              {t('equipment.review')}
            </Button>
          </>
        ) : (
          <>
            <dl className="space-y-2 rounded-[var(--radius-control)] bg-tint-warn p-3">
              <Row k={t('equipment.from')} v={dateTime(fromLocalInput(draft.start), i18n.language)} />
              <Row k={t('equipment.to')} v={dateTime(fromLocalInput(draft.end), i18n.language)} />
              {storage && <Row k={t('equipment.quantity')} v={crew ? t('equipment.heads', { n: draft.quantity }) : `${draft.quantity} ${unit}`} />}
              <Row k={t('equipment.rate')} v={`₹${money(resource.rate)} / ${t('equipment.unit.' + resource.rate_unit)}`} />
            </dl>
            {quote.data?.units !== undefined && <QuoteBlock q={quote.data} />}
            {quote.isError && <ErrorList error={quote.error} />}
            <Field label={t('equipment.note')} htmlFor="b-note">
              <input id="b-note" className="input" maxLength={300} value={draft.note} onChange={set('note')} />
            </Field>
            <p className="text-sm muted">{t('equipment.priceNote')}</p>
            <ErrorList error={send.error} />
            {/* Confirm sits at the bottom, in thumb reach; Back is the quieter action above it. */}
            <Button variant="secondary" onClick={() => setStep(1)}>{t('common.back')}</Button>
            <Button variant="accent" icon="check" block loading={send.isPending} onClick={() => send.mutate()}>
              {t('equipment.sendRequest')}
            </Button>
          </>
        )}
      </div>
    </Sheet>
  )
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="muted">{k}</dt>
      <dd className="text-right font-semibold">{v}</dd>
    </div>
  )
}

/** "3 days (56 hours rounded up)" and the sum, so the total is arithmetic the farmer can check. */
function QuoteBlock({ q }: { q: Quote }) {
  const { t } = useTranslation()
  const unit = t(`equipment.billingUnit.${q.billing_unit}`, { count: q.units })
  const exact = Number(q.hours) === q.units * (q.billing_unit === 'day' ? 24 : 1)
  return (
    <div className="space-y-1 rounded-[var(--radius-control)] border border-line p-3" aria-live="polite">
      <p className="font-bold">
        {t(exact ? 'equipment.quoteExact' : 'equipment.quoteRounded', { count: q.units, unit, hours: q.hours })}
      </p>
      <p className="text-sm">
        {q.heads
          ? t('equipment.quoteSumCrew', { rate: money(q.rate), heads: q.heads, units: q.units, unit, total: money(q.total) })
          : t('equipment.quoteSum', { rate: money(q.rate), units: q.units, unit, total: money(q.total) })}
      </p>
    </div>
  )
}
