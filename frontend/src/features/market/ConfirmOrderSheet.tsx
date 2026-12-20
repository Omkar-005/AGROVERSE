import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PhoneHint } from '../../components/PhoneHint'
import { Button, LinkButton } from '../../components/ui/Button'
import { Sheet } from '../../components/ui/Sheet'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { money } from '../../lib/format'
import type { Order } from './types'

export const MAX_ADVANCE = 50

/** Whole-number percentage in 0..50, or null when the text is not one. */
export function parsePercent(text: string): number | null {
  if (!/^\d{1,3}$/.test(text.trim())) return null
  const n = Number(text)
  return n >= 0 && n <= MAX_ADVANCE ? n : null
}

/** Preview only (paise, half up). The server computes the real amount and stores it. */
export function previewAdvance(total: string, percent: number): string {
  const paise = Math.round(Number(total) * 100)
  return (Math.floor((paise * percent + 50) / 100) / 100).toFixed(2)
}

/**
 * The farmer confirms an order and picks the advance the buyer will pay them directly.
 * Percent is a named field of the confirm action; the amount is never sent.
 */
export function ConfirmOrderSheet({
  order, hasPhone, onClose,
}: { order: Order; hasPhone: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [text, setText] = useState('0')
  const key = useRef(crypto.randomUUID()) // a dropped connection can resend this safely
  const pct = parsePercent(text)
  const confirm = useMutation({
    mutationFn: () =>
      api<Order>(`/market/orders/${order.id}/confirm/`, {
        method: 'POST', idempotencyKey: key.current, body: { advance_percent: pct ?? 0 },
      }),
    onSuccess: (o) => {
      qc.setQueryData(['order', order.id], o)
      void qc.invalidateQueries({ queryKey: ['orders'] })
      toast(t('orders.updated'))
      onClose()
    },
  })
  return (
    <Sheet open title={t('orders.confirmSheet.title')} onClose={onClose}>
      <div className="space-y-4">
        <Field
          label={t('orders.confirmSheet.percent')} htmlFor="adv-pct"
          error={pct === null ? t('orders.confirmSheet.percentError', { max: MAX_ADVANCE }) : undefined}
          hint={t('orders.confirmSheet.percentHint', { max: MAX_ADVANCE })}
        >
          <input id="adv-pct" className="input" inputMode="numeric" value={text}
            onChange={(e) => setText(e.target.value.replace(/\D/g, '').slice(0, 3))} />
        </Field>
        {pct !== null && pct > 0 && (
          <p className="rounded-[var(--radius-control)] bg-tint-info p-3 font-semibold" data-testid="advance-preview">
            {t('orders.advance.line', { amount: money(previewAdvance(order.total_amount, pct)), percent: pct, total: money(order.total_amount) })}
          </p>
        )}
        {!hasPhone && (
          <div className="space-y-2 rounded-[var(--radius-control)] bg-tint-warn p-3" data-testid="no-phone-hint">
            <PhoneHint />
            <LinkButton to="/profile" variant="secondary">{t('orders.confirmSheet.addPhone')}</LinkButton>
          </div>
        )}
        <ErrorList error={confirm.error} />
        <Button variant="accent" icon="check" block loading={confirm.isPending} disabled={pct === null} onClick={() => confirm.mutate()}>
          {t('orders.action.confirm')}
        </Button>
      </div>
    </Sheet>
  )
}
