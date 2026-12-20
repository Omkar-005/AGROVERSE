import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { LANGUAGES, type Language } from '../lib/i18n'
import { signInLanguage } from '../lib/signInLanguage'
import type { Me } from '../lib/types'

const SHORT: Record<Language, string> = { mr: 'मराठी', hi: 'हिन्दी', en: 'English' }

/** Three always-visible buttons, not a dropdown: a farmer should never hunt for their language. */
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
    <div role="radiogroup" aria-label={t('language.label')} className="inline-flex rounded-[var(--radius-control)] bg-[#EFE9D8] p-1">
      {LANGUAGES.map((l) => {
        const on = i18n.resolvedLanguage === l
        return (
          <button
            key={l} type="button" role="radio" aria-checked={on} lang={l} onClick={() => void choose(l)}
            className={`min-h-[44px] min-w-[44px] shrink-0 whitespace-nowrap rounded-[10px] px-1.5 text-[15px] font-semibold sm:px-3.5 ${on ? 'bg-field text-white' : 'text-ink'}`}
          >
            {SHORT[l]}
          </button>
        )
      })}
    </div>
  )
}
