import i18n from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'
import en from '../locales/en.json'
import hi from '../locales/hi.json'
import mr from '../locales/mr.json'

export const LANGUAGES = ['mr', 'hi', 'en'] as const
export type Language = (typeof LANGUAGES)[number]

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: { en: { translation: en }, hi: { translation: hi }, mr: { translation: mr } },
    fallbackLng: 'en',
    supportedLngs: [...LANGUAGES],
    interpolation: { escapeValue: false },
    detection: { order: ['localStorage', 'navigator'], caches: ['localStorage'] },
  })

// Keep <html lang> in step with the UI language (screen readers, hyphenation, Devanagari font choice).
const syncLang = (lng: string) => {
  document.documentElement.lang = lng.split('-')[0]
}
i18n.on('languageChanged', syncLang)
i18n.on('initialized', () => syncLang(i18n.language))

export default i18n
