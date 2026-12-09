import { describe, expect, it } from 'vitest'
import { toGeoPoint, toLatLng } from './geo'

describe('geo', () => {
  it('GeoJSON is [lng, lat]; Leaflet is [lat, lng]', () => {
    const p = toGeoPoint(19.9975, 73.7898)
    expect(p.coordinates).toEqual([73.7898, 19.9975])
    expect(toLatLng(p)).toEqual([19.9975, 73.7898])
  })
  it('rounds to 6 decimals', () => {
    expect(toGeoPoint(19.123456789, 73.987654321).coordinates).toEqual([73.987654, 19.123457])
  })
})
