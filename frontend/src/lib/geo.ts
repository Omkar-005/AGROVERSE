import type { GeoPoint } from './types'

export const NASHIK: [number, number] = [19.9975, 73.7898] // [lat, lng] for Leaflet

export function toGeoPoint(lat: number, lng: number): GeoPoint {
  return { type: 'Point', coordinates: [round6(lng), round6(lat)] }
}

/** GeoJSON is [lng, lat]; Leaflet wants [lat, lng]. */
export function toLatLng(p: GeoPoint): [number, number] {
  return [p.coordinates[1], p.coordinates[0]]
}

export function round6(n: number): number {
  return Math.round(n * 1e6) / 1e6
}

export function formatPoint(p: GeoPoint): string {
  const [lat, lng] = toLatLng(p)
  return `${lat.toFixed(5)}, ${lng.toFixed(5)}`
}
