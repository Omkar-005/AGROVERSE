import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { LANGUAGES, type Language } from '../lib/i18n'
import type { Me } from '../lib/types'

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()

  async function choose(lng: Language) {
    await i18n.changeLanguage(lng)
    if (user) {
      // Persist the preference so it follows the user across devices.
      const me = await api<Me>('/auth/me/', { method: 'PATCH', body: { preferred_language: lng } })
      qc.setQueryData(['me'], me)
    }
  }

  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="sr-only">{t('language.label')}</span>
      <select
        aria-label={t('language.label')}
        className="input w-auto"
        value={i18n.resolvedLanguage}
        onChange={(e) => void choose(e.target.value as Language)}
      >
        {LANGUAGES.map((l) => (
          <option key={l} value={l}>
            {t(`language.${l}`)}
          </option>
        ))}
      </select>
    </label>
  )
}
