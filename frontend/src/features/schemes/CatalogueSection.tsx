import { useTranslation } from 'react-i18next'
import { Card } from '../../components/ui/Card'
import { StatusPill } from '../../components/ui/StatusPill'
import { dateOnly } from '../../lib/format'
import type { CatalogueEntry } from './types'

/** Information only: no verdict, no "eligible", no "likely". The wording is the same on every card. */
function CatalogueCard({ entry }: { entry: CatalogueEntry }) {
  const { t, i18n } = useTranslation()
  return (
    <Card as="li" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-xl">{entry.name}</h3>
        <StatusPill tone="neutral">{t('schemes.catalogue.label')}</StatusPill>
      </div>
      <p className="text-sm muted">{entry.department} · {t(`schemes.catalogue.level.${entry.level}`)}</p>
      <p>{entry.benefit_text}</p>
      {i18n.resolvedLanguage !== 'en' && (
        <p className="text-sm muted">{t('schemes.catalogue.pending')}</p>
      )}
      <p className="text-sm muted">
        {t('schemes.catalogue.source', {
          name: entry.source_name,
          date: dateOnly(entry.source_read_on, i18n.language),
        })}
      </p>
      <a className="btn btn-outline w-full" href={entry.official_url} target="_blank" rel="noreferrer noopener">
        {t('schemes.catalogue.open')}
      </a>
    </Card>
  )
}

/**
 * Below the rule-checked list. With no search, only the entries that match facts already in the
 * profile ("May be relevant to you"); with a search, every entry that matches the words.
 */
export function CatalogueSection({ entries, searching }: { entries: CatalogueEntry[]; searching: boolean }) {
  const { t } = useTranslation()
  if (entries.length === 0) return null
  return (
    <section className="space-y-3" aria-labelledby="catalogue-title">
      <h2 id="catalogue-title" className="text-xl">
        {t(searching ? 'schemes.catalogue.titleSearch' : 'schemes.catalogue.title')}
      </h2>
      <p className="text-sm muted">{t('schemes.catalogue.intro')}</p>
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {entries.map((e) => <CatalogueCard key={e.id} entry={e} />)}
      </ul>
    </section>
  )
}
