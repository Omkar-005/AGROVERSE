import { useTranslation } from 'react-i18next'
import { errorMessages } from '../../lib/api'
import { Button } from './Button'
import { Icon } from './Icon'
import { WheatSprig } from './Illustrations'

export function EmptyState({
  title, hint, action,
}: { title: string; hint?: string; action?: React.ReactNode }) {
  return (
    <div className="enter relative flex flex-col items-center gap-3 overflow-hidden rounded-[var(--radius-card)] border-2 border-dashed border-line bg-paper p-8 text-center">
      <WheatSprig className="h-24 w-20" opacity={0.55} />
      <p className="text-lg font-semibold">{title}</p>
      {hint && <p className="max-w-sm muted">{hint}</p>}
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error?: unknown; onRetry?: () => void }) {
  const { t } = useTranslation()
  const msgs = errorMessages(error)
  return (
    <div role="alert" className="enter flex flex-col items-center gap-3 rounded-[var(--radius-card)] bg-tint-err p-6 text-center">
      <Icon name="alert" size={36} className="text-chilli" />
      <p className="text-lg font-semibold text-chilli">{t('ui.errorTitle')}</p>
      <p className="text-ink">{msgs[0] ?? t('errors.generic')}</p>
      {onRetry && <Button variant="secondary" icon="refresh" onClick={onRetry}>{t('common.retry')}</Button>}
    </div>
  )
}
