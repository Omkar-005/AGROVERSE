import { useTranslation } from 'react-i18next'
import type { Page } from '../lib/types'
import { Button } from './ui/Button'

export function Pager<T>({
  page, data, onChange,
}: { page: number; data: Page<T> | undefined; onChange: (p: number) => void }) {
  const { t } = useTranslation()
  if (!data || (!data.next && !data.previous)) return null
  return (
    <nav className="flex items-center justify-between gap-2 pt-2" aria-label={t('common.page', { n: page })}>
      <Button variant="secondary" icon="back" disabled={!data.previous} onClick={() => onChange(page - 1)}>
        {t('common.prev')}
      </Button>
      <span className="muted">{t('common.page', { n: page })}</span>
      <Button variant="secondary" disabled={!data.next} onClick={() => onChange(page + 1)}>
        {t('common.next')}
      </Button>
    </nav>
  )
}
