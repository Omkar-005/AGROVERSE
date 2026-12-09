import { useTranslation } from 'react-i18next'

export function DemoBadge({ show }: { show: boolean }) {
  const { t } = useTranslation()
  if (!show) return null
  return (
    <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">
      {t('demo.label')}
    </span>
  )
}
