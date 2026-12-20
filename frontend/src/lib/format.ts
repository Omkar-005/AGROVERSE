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

/** A full timestamp ("2026-12-11T10:00:00Z") shown as a date only, in the UI language and the viewer's own day. */
export function dateOfTimestamp(iso: string, lng: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const base = ['mr', 'hi', 'en'].includes(lng) ? lng : 'en'
  return new Intl.DateTimeFormat(`${base}-IN-u-nu-latn`, { dateStyle: 'medium' }).format(d)
}

/** A calendar date ("2027-01-08", no time zone) in the UI language: "8 Jan 2027". */
export function dateOnly(isoDate: string, lng: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  if (!y || !m || !d) return isoDate
  const base = ['mr', 'hi', 'en'].includes(lng) ? lng : 'en'
  // Build in UTC and format in UTC so the day never shifts with the viewer's time zone.
  return new Intl.DateTimeFormat(`${base}-IN-u-nu-latn`, { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, d)))
}

/** ISO instant -> value for <input type="datetime-local"> in the device's time zone. */
export function toLocalInput(iso: string): string {
  const d = new Date(iso)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}

/** <input type="datetime-local"> value (device time zone) -> ISO instant the API wants. */
export function fromLocalInput(v: string): string {
  return new Date(v).toISOString()
}
