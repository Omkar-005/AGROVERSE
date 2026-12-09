import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../../components/DemoBadge'
import { LinkButton } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import type { IconName } from '../../components/ui/Icon'
import { StatusPill, type Tone } from '../../components/ui/StatusPill'
import type { Order } from './types'
import { money } from '../../lib/format'

export const ORDER_TONE: Record<string, { tone: Tone; icon: IconName }> = {
  pending: { tone: 'warn', icon: 'clock' },
  confirmed: { tone: 'info', icon: 'check' },
  dispatched: { tone: 'info', icon: 'truck' },
  delivered: { tone: 'ok', icon: 'package' },
  completed: { tone: 'ok', icon: 'check' },
  cancelled: { tone: 'err', icon: 'x' },
}

export function OrderStatus({ status }: { status: string }) {
  const { t } = useTranslation()
  const s = ORDER_TONE[status] ?? { tone: 'neutral' as Tone, icon: 'info' as IconName }
  return <StatusPill tone={s.tone} icon={s.icon}>{t('orders.statusName.' + status)}</StatusPill>
}

export function OrderCard({ order: o }: { order: Order }) {
  const { t } = useTranslation()
  return (
    <Card as="li" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="text-lg font-bold">
          {o.lines.map((l) => t(`crops.${l.crop}`, l.crop)).join(', ')}
          <DemoBadge show={o.is_demo_data} />
        </p>
        <OrderStatus status={o.status} />
      </div>
      <p className="muted">{t('orders.buyer')}: {o.buyer_name}</p>
      <p className="text-xl font-bold text-soil">₹{money(o.total_amount)}</p>
      <LinkButton variant="secondary" to={`/orders/${o.id}`} icon="chevron" block>{t('orders.view')}</LinkButton>
    </Card>
  )
}
