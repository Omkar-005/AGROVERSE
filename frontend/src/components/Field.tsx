import { useTranslation } from 'react-i18next'

interface Props {
  label: string
  error?: string
  hint?: string
  children: React.ReactNode
  htmlFor?: string
}

/** Label + control + error. `error` is an i18n key (zod messages are keys, not English). */
export function Field({ label, error, hint, children, htmlFor }: Props) {
  const { t } = useTranslation()
  return (
    <div className="space-y-1">
      <label htmlFor={htmlFor} className="block text-sm font-medium">
        {label}
      </label>
      {children}
      {hint && <p className="text-sm text-muted">{hint}</p>}
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {t(error)}
        </p>
      )}
    </div>
  )
}
