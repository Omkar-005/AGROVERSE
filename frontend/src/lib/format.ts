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

/**
 * "5 minutes ago", "yesterday" in the UI language, Latin digits. Older than a week it is a date.
 * `now` is a parameter so a test can fix the clock.
 */
export function relativeTime(iso: string, lng: string, now: number = Date.now()): string {
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) return ''
  const base = ['mr', 'hi', 'en'].includes(lng) ? lng : 'en'
  const seconds = Math.round((then - now) / 1000) // negative = in the past
  const abs = Math.abs(seconds)
  const rtf = new Intl.RelativeTimeFormat(`${base}-IN-u-nu-latn`, { numeric: 'auto' })
  if (abs < 45) return rtf.format(0, 'second')
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), 'minute')
  if (abs < 86400) return rtf.format(Math.round(seconds / 3600), 'hour')
  if (abs < 7 * 86400) return rtf.format(Math.round(seconds / 86400), 'day')
  return dateOfTimestamp(iso, lng)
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
