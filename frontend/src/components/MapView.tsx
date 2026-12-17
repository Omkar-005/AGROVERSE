import L from 'leaflet'
import { useEffect, useState } from 'react'
import { MapContainer, Marker, Popup, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import { MapSearch } from './MapSearch'
import { NASHIK } from '../lib/geo'

/**
 * Pins are a 44 x 44 px touch target (standing mobile rule); Leaflet's default icon is 25 x 41.
 * The drawn pin is centred in the target and its tip sits on the coordinate (anchor bottom-centre).
 */
const PIN = L.divIcon({
  className: 'agro-pin',
  html: '<svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true"><path d="M22 41s10-8.6 10-16a10 10 0 1 0-20 0c0 7.4 10 16 10 16Z" fill="#2A6F97" stroke="#fff" stroke-width="2"/><circle cx="22" cy="25" r="4" fill="#fff"/></svg>',
  iconSize: [44, 44],
  iconAnchor: [22, 41],
  popupAnchor: [0, -38],
})

export interface MapPoint {
  id: string
  lat: number
  lng: number
  label?: string
}

function ClickToPick({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) })
  return null
}

/** Moves the map when a searched place or the GPS fix is chosen. */
function FlyTo({ target }: { target: [number, number] | null }) {
  const map = useMap()
  useEffect(() => {
    if (target) map.setView(target, Math.max(map.getZoom(), 16))
  }, [map, target])
  return null
}

interface Props {
  points: MapPoint[]
  onPick?: (lat: number, lng: number) => void
  center?: [number, number]
  zoom?: number
  heightClass?: string
}

/** OpenStreetMap tiles: free, no key. Heavy production use should self-host tiles. */
export function MapView({ points, onPick, center, zoom = 10, heightClass = 'h-72' }: Props) {
  const c = center ?? (points[0] ? [points[0].lat, points[0].lng] : NASHIK)
  const [fly, setFly] = useState<[number, number] | null>(null)
  const choose = (lat: number, lng: number) => { setFly([lat, lng]); onPick?.(lat, lng) }
  return (
    <div className="space-y-3">
      {onPick && <MapSearch onChoose={choose} />}
      <MapContainer
        center={c as [number, number]}
        zoom={zoom}
        scrollWheelZoom={false}
        className={`${heightClass} w-full rounded-md border border-line`}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FlyTo target={fly} />
        {onPick && <ClickToPick onPick={onPick} />}
        {points.map((p) => (
          <Marker key={p.id} position={[p.lat, p.lng]} icon={PIN}>
            {p.label && <Popup>{p.label}</Popup>}
          </Marker>
        ))}
      </MapContainer>
    </div>
  )
}
