import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../lib/api'
import { money } from '../lib/format'
import { ErrorList } from './ErrorList'
import { Field } from './Field'
import { Button } from './ui/Button'
import { Sheet } from './ui/Sheet'
import { useToast } from './ui/Toast'

/**
 * Record a payment made outside the app (cash, UPI, bank). The same sheet serves an order and a
 * booking: `endpoint` is the payable's own `payments/` action; the server keeps the ledger and
 * refuses to go over the total (409), this only shows what is left.
 */
export function PaymentSheet({
  endpoint, remaining, invalidate, onClose, advancePending,
}: { endpoint: string; remaining: string; invalidate: readonly unknown[][]; onClose: () => void; advancePending?: string }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const left = Number(remaining)
  const [amount, setAmount] = useState(left > 0 ? left.toFixed(2) : '')
  const [method, setMethod] = useState<'upi' | 'cash' | 'bank'>('upi')
  const [ref, setRef] = useState('')
  const key = useRef(crypto.randomUUID()) // a dropped connection can resend this safely
  const pay = useMutation({
    mutationFn: () =>
      api(endpoint, { method: 'POST', idempotencyKey: key.current, body: { amount, method, upi_reference: ref } }),
    onSuccess: () => {
      toast(t('payments.recorded'))
      onClose()
      return Promise.all(invalidate.map((queryKey) => qc.invalidateQueries({ queryKey })))
    },
  })
  return (
    <Sheet open title={t('payments.record')} onClose={onClose}>
      <div className="space-y-4">
        <p className="rounded-[var(--radius-control)] bg-tint-info p-3">{t('payments.manualNote')}</p>
        {advancePending && (
          <p className="rounded-[var(--radius-control)] bg-tint-warn p-3 font-semibold" data-testid="advance-unconfirmed">
            {t('payments.advanceNotConfirmed', { amount: money(advancePending) })}
          </p>
        )}
        <Field label={t('payments.amount')} hint={t('payments.remaining', { amount: money(left.toFixed(2)) })} htmlFor="p-amt">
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
