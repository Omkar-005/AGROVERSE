import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { LANGUAGES, type Language } from '../lib/i18n'
import { signInLanguage } from '../lib/signInLanguage'
import type { Me } from '../lib/types'

const SHORT: Record<Language, string> = { mr: 'मराठी', hi: 'हिन्दी', en: 'English' }

/** A dropdown: on a phone the native picker opens full screen, with each language in its own script. */
export function LanguageSwitcher() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()

  async function choose(lng: Language) {
    await i18n.changeLanguage(lng)
    if (!user) signInLanguage.pick(lng) // signed out: remember it for the sign-in that follows
    if (user) {
      const me = await api<Me>('/auth/me/', { method: 'PATCH', body: { preferred_language: lng } })
      qc.setQueryData(['me'], me)
    }
  }

  return (
    <select
      aria-label={t('language.label')}
      value={i18n.resolvedLanguage}
      onChange={(e) => void choose(e.target.value as Language)}
      className="min-h-[44px] w-auto max-w-[8.5rem] shrink-0 rounded-[var(--radius-control)] border border-line bg-[#EFE9D8] px-2 text-[15px] font-semibold text-ink"
    >
      {LANGUAGES.map((l) => (
        <option key={l} value={l} lang={l}>{SHORT[l]}</option>
      ))}
    </select>
  )
}
