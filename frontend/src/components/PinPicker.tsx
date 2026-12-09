import { useTranslation } from 'react-i18next'
import { formatPoint, toGeoPoint, toLatLng } from '../lib/geo'
import type { GeoPoint } from '../lib/types'
import { MapView } from './LazyMap'
import { Button } from './ui/Button'
import { Card } from './ui/Card'

/** Map-first step: tap to drop a pin, then continue to the details sheet. */
export function PinPicker({
  title, hint, point, onPoint, onNext, onCancel,
}: {
  title: string; hint: string; point: GeoPoint | null
  onPoint: (p: GeoPoint) => void; onNext: () => void; onCancel: () => void
}) {
  const { t } = useTranslation()
  return (
    <Card as="section" className="space-y-3">
      <h2 className="text-xl text-field">{title}</h2>
      <p className="muted">{hint}</p>
      <MapView
        heightClass="h-80"
        points={point ? [{ id: 'pin', lat: toLatLng(point)[0], lng: toLatLng(point)[1] }] : []}
        center={point ? toLatLng(point) : undefined}
        onPick={(lat, lng) => onPoint(toGeoPoint(lat, lng))}
      />
      <p role="status" className={point ? 'font-semibold text-field' : 'muted'}>
        {point ? t('farms.pointSet', { point: formatPoint(point) }) : t('farms.pointMissing')}
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        <Button variant="accent" icon="chevron" disabled={!point} onClick={onNext}>{t('farms.next')}</Button>
        <Button variant="secondary" onClick={onCancel}>{t('common.cancel')}</Button>
      </div>
    </Card>
  )
}
