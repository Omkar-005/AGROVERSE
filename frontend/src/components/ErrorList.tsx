import { useTranslation } from 'react-i18next'
import { errorCode, errorMessages } from '../lib/api'
import { dateTime, money } from '../lib/format'
import { Icon } from './ui/Icon'

/** A coded business-rule error is shown in the UI language; anything else uses the server text, else a generic line. */
export function ErrorList({ error }: { error: unknown }) {
  const { t, i18n } = useTranslation()
  if (!error) return null
  const coded = errorCode(error)
  const key = coded ? `apiErrors.${coded.code}` : ''
  const when = (v?: string) => (v ? dateTime(v, i18n.language) : v)
  const params = coded
    ? { ...coded.params, declared: money(coded.params.declared), remaining: money(coded.params.remaining), starts_at: when(coded.params.starts_at), ends_at: when(coded.params.ends_at) }
    : {}
  const msgs = coded && i18n.exists(key) ? [t(key, params)] : errorMessages(error)
  return (
    <div role="alert" className="flex gap-2 rounded-[var(--radius-control)] bg-tint-err p-3 text-sm font-semibold text-chilli">
      <Icon name="alert" size={20} />
      <div>{msgs.length ? msgs.map((m) => <p key={m}>{m}</p>) : <p>{t('errors.generic')}</p>}</div>
    </div>
  )
}
