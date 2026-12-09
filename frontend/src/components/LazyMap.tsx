import { lazy, Suspense } from 'react'
import { Skeleton } from './ui/Skeleton'
import type { ComponentProps } from 'react'

const Inner = lazy(() => import('./MapView').then((m) => ({ default: m.MapView })))
export type { MapPoint } from './MapView'

/** Leaflet is ~150 KB: it loads only on screens that show a map. */
export function MapView(props: ComponentProps<typeof Inner>) {
  return (
    <Suspense fallback={<Skeleton className="h-72 w-full" />}>
      <Inner {...props} />
    </Suspense>
  )
}
