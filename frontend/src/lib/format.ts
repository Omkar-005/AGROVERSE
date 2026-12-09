/**
 * Display helpers. Money and quantity arrive from the API as exact decimal strings, so these work on
 * the string and never go through a float. Digits are always Latin (0-9) in every language, so a
 * rupee figure looks the same in Marathi, Hindi and English.
 */

/** "64800.00" -> "64,800"; "1234567.5" -> "12,34,567.50" (Indian grouping; ".00" is dropped). */
export function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return ''
  const s = String(value)
  const neg = s.startsWith('-')
  const [int = '0', fracRaw = ''] = s.replace('-', '').split('.')
  const last3 = int.slice(-3)
  const rest = int.slice(0, -3)
  const grouped = rest ? `${rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',')},${last3}` : last3
  const frac = fracRaw.replace(/0+$/, '')
  return `${neg ? '-' : ''}${grouped}${frac ? '.' + (frac.length === 1 ? frac + '0' : frac) : ''}`
}

/** "10.000" -> "10"; "5.500" -> "5.5". */
export function qty(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return ''
  const s = String(value)
  return s.includes('.') ? s.replace(/0+$/, '').replace(/\.$/, '') : s
}

/** Locale-aware date and time, day before month, Latin digits. */
export function dateTime(iso: string, lng: string): string {
  const base = ['mr', 'hi', 'en'].includes(lng) ? lng : 'en'
  return new Intl.DateTimeFormat(`${base}-IN-u-nu-latn`, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso))
}
