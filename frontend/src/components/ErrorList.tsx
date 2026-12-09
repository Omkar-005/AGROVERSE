import { useTranslation } from 'react-i18next'
import { errorMessages } from '../lib/api'
import { Icon } from './ui/Icon'

/** Server messages come from the API as-is; if there are none we show the generic key. */
export function ErrorList({ error }: { error: unknown }) {
  const { t } = useTranslation()
  if (!error) return null
  const msgs = errorMessages(error)
  return (
    <div role="alert" className="flex gap-2 rounded-[var(--radius-control)] bg-tint-err p-3 text-sm font-semibold text-chilli">
      <Icon name="alert" size={20} />
      <div>{msgs.length ? msgs.map((m) => <p key={m}>{m}</p>) : <p>{t('errors.generic')}</p>}</div>
    </div>
  )
}
