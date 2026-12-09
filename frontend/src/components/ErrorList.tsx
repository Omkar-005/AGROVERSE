import { useTranslation } from 'react-i18next'
import { errorMessages } from '../lib/api'

/** Server messages come from the API as-is; if there are none we show the generic key. */
export function ErrorList({ error }: { error: unknown }) {
  const { t } = useTranslation()
  if (!error) return null
  const msgs = errorMessages(error)
  return (
    <div role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-800">
      {msgs.length ? msgs.map((m) => <p key={m}>{m}</p>) : <p>{t('errors.generic')}</p>}
    </div>
  )
}
