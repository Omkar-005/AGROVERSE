import { useTranslation } from 'react-i18next'
import type { Page } from '../lib/types'

export function Pager<T>({
  page,
  data,
  onChange,
}: {
  page: number
  data: Page<T> | undefined
  onChange: (p: number) => void
}) {
  const { t } = useTranslation()
  if (!data || (!data.next && !data.previous)) return null
  return (
    <nav className="flex items-center justify-between gap-2 pt-2">
      <button className="btn btn-outline" disabled={!data.previous} onClick={() => onChange(page - 1)}>
        {t('common.prev')}
      </button>
      <span className="text-sm text-muted">{t('common.page', { n: page })}</span>
      <button className="btn btn-outline" disabled={!data.next} onClick={() => onChange(page + 1)}>
        {t('common.next')}
      </button>
    </nav>
  )
}
