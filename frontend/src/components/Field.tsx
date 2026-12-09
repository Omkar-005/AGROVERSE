import { useTranslation } from 'react-i18next'
import { Icon } from './ui/Icon'

interface Props {
  label: string
  error?: string
  hint?: string
  children: React.ReactNode
  htmlFor?: string
}

/** Visible label + control + inline error. `error` is an i18n key (zod messages are keys). */
export function Field({ label, error, hint, children, htmlFor }: Props) {
  const { t } = useTranslation()
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-base font-semibold">
        {label}
      </label>
      {children}
      {hint && <p className="text-sm muted">{hint}</p>}
      {error && (
        <p role="alert" className="flex items-start gap-1.5 text-sm font-semibold text-chilli">
          <Icon name="alert" size={18} className="mt-0.5" />
          {t(error, { defaultValue: error })}
        </p>
      )}
    </div>
  )
}
