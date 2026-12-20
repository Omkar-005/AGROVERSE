/**
 * Place search through OpenStreetMap Nominatim: free, no account, no key.
 * Public-server policy: at most one request per second, no autocomplete, so the caller searches only
 * when the person submits. The query text is sent to nominatim.openstreetmap.org.
 */
export interface Place {
  label: string
  lat: number
  lng: number
}

const ENDPOINT = 'https://nominatim.openstreetmap.org/search'

export async function searchPlaces(query: string, language: string, signal?: AbortSignal): Promise<Place[]> {
  const q = query.trim()
  if (!q) return []
  const params = new URLSearchParams({
    q, format: 'jsonv2', limit: '6', countrycodes: 'in', addressdetails: '0', 'accept-language': language,
  })
  const res = await fetch(`${ENDPOINT}?${params}`, { signal, headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`geocode ${res.status}`)
  const rows: unknown = await res.json()
  if (!Array.isArray(rows)) throw new Error('geocode bad response')
  const out: Place[] = []
  for (const r of rows as Record<string, unknown>[]) {
    const lat = Number(r.lat)
    const lng = Number(r.lon)
    const label = typeof r.display_name === 'string' ? r.display_name : ''
    if (label && Number.isFinite(lat) && Number.isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
      out.push({ label, lat, lng })
    }
  }
  return out
}

const REVERSE = 'https://nominatim.openstreetmap.org/reverse'
const pick = (a: Record<string, unknown>, keys: string[]) => {
  for (const k of keys) if (typeof a[k] === 'string' && a[k]) return a[k] as string
  return ''
}

/**
 * "Village, Taluka, District" for a map point, or '' when the lookup fails. A naming problem must
 * never block a listing, so every failure is an empty string. English names are stored so every
 * buyer reads the same text. The point is sent to nominatim.openstreetmap.org.
 */
export async function reversePlaceName(lat: number, lng: number, signal?: AbortSignal): Promise<string> {
  try {
    const params = new URLSearchParams({
      lat: lat.toFixed(6), lon: lng.toFixed(6), format: 'jsonv2', zoom: '14', addressdetails: '1', 'accept-language': 'en',
    })
    const res = await fetch(`${REVERSE}?${params}`, { signal, headers: { Accept: 'application/json' } })
    if (!res.ok) return ''
    const data = (await res.json()) as { address?: Record<string, unknown> }
    const a = data.address
    if (!a || typeof a !== 'object') return ''
    const parts: string[] = []
    for (const keys of [
      ['village', 'hamlet', 'town', 'city', 'suburb', 'neighbourhood', 'locality'],
      ['county', 'municipality', 'subdistrict'],
      ['state_district', 'district'],
    ]) {
      const v = pick(a, keys)
      if (v && !parts.includes(v)) parts.push(v)
    }
    return parts.join(', ').slice(0, 160)
  } catch {
    return ''
  }
}
