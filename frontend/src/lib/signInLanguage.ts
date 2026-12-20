import type { Language } from './i18n'

/**
 * The language a person tapped on the sign-in screen, before there was an account to save it to.
 * Sign-in uses it once: that session keeps it, and it is saved to the account only if it differs
 * from what the account already has. Not tapped = the account's saved language applies.
 */
let picked: Language | null = null

export const signInLanguage = {
  pick(lng: Language) { picked = lng },
  take(): Language | null { const v = picked; picked = null; return v },
  clear() { picked = null },
}
