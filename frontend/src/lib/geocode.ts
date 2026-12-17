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
