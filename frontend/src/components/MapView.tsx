import L from 'leaflet'
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png'
import markerIcon from 'leaflet/dist/images/marker-icon.png'
import markerShadow from 'leaflet/dist/images/marker-shadow.png'
import { MapContainer, Marker, Popup, TileLayer, useMapEvents } from 'react-leaflet'
import { NASHIK } from '../lib/geo'

// Bundlers break Leaflet's default icon URL detection; set it explicitly.
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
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
  return (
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
      {onPick && <ClickToPick onPick={onPick} />}
      {points.map((p) => (
        <Marker key={p.id} position={[p.lat, p.lng]}>
          {p.label && <Popup>{p.label}</Popup>}
        </Marker>
      ))}
    </MapContainer>
  )
}
