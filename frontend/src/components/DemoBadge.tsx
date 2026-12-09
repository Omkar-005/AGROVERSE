import { useTranslation } from 'react-i18next'

export function DemoBadge({ show }: { show: boolean }) {
  const { t } = useTranslation()
  if (!show) return null
  return (
    <span className="ml-2 inline-block rounded-full bg-tint-warn px-2.5 py-0.5 text-xs font-bold text-soil">
      {t('demo.label')}
    </span>
  )
}
