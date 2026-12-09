import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { MapView } from '../../components/MapView'
import { api } from '../../lib/api'
import { formatPoint, toGeoPoint, toLatLng } from '../../lib/geo'
import type { GeoPoint, Unit } from '../../lib/types'
import type { Crop, Listing } from './types'

const num = (v: string) => v.trim() !== '' && Number(v) > 0
const schema = z.object({
  crop: z.string().min(1, 'validation.required'),
  grade: z.enum(['A', 'B', 'C']),
  quantity: z.string().refine(num, 'validation.positive'),
  unit: z.string().min(1, 'validation.required'),
  price_per_unit: z.string().refine(num, 'validation.positive'),
  available_from: z.string().min(1, 'validation.required'),
  description: z.string(),
})
type Form = z.infer<typeof schema>

export function ListingForm({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const crops = useQuery({ queryKey: ['crops'], queryFn: () => api<Crop[]>('/market/crops/'), staleTime: Infinity })
  const units = useQuery({ queryKey: ['units'], queryFn: () => api<Unit[]>('/units/'), staleTime: Infinity })
  const [point, setPoint] = useState<GeoPoint | null>(null)
  const [pointError, setPointError] = useState(false)
  const form = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: {
      crop: '', grade: 'B', quantity: '', unit: 'quintal', price_per_unit: '',
      available_from: new Date().toISOString().slice(0, 10), description: '',
    },
  })
  // Options arrive after first render; re-apply the default so the select and the form agree.
  useEffect(() => {
    if (units.data) form.setValue('unit', 'quintal')
  }, [units.data, form])
  const { errors } = form.formState
  const save = useMutation({
    mutationFn: (v: Form) => api<Listing>('/market/listings/', { method: 'POST', body: { ...v, location: point } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['listings'] })
      onDone()
    },
  })

  return (
    <form
      className="card space-y-4"
      noValidate
      onSubmit={form.handleSubmit((v) => {
        if (!point) return setPointError(true)
        save.mutate(v)
      })}
    >
      <h3 className="text-lg font-semibold">{t('listings.add')}</h3>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label={t('listings.crop')} error={errors.crop?.message} htmlFor="l-crop">
          <select id="l-crop" className="input" {...form.register('crop')}>
            <option value="">—</option>
            {(crops.data ?? []).map((c) => (
              <option key={c.code} value={c.code}>{t(`crops.${c.code}`, c.name)}</option>
            ))}
          </select>
        </Field>
        <Field label={t('listings.grade')} htmlFor="l-grade">
          <select id="l-grade" className="input" {...form.register('grade')}>
            {['A', 'B', 'C'].map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
        </Field>
        <Field label={t('listings.quantity')} error={errors.quantity?.message} htmlFor="l-qty">
          <input id="l-qty" className="input" inputMode="decimal" {...form.register('quantity')} />
        </Field>
        <Field label={t('listings.unit')} error={errors.unit?.message} htmlFor="l-unit">
          <select id="l-unit" className="input" {...form.register('unit')}>
            {(units.data ?? []).filter((u) => u.dimension === 'mass').map((u) => (
              <option key={u.code} value={u.code}>{u.name}</option>
            ))}
          </select>
        </Field>
        <Field label={t('listings.price')} error={errors.price_per_unit?.message} htmlFor="l-price">
          <input id="l-price" className="input" inputMode="decimal" {...form.register('price_per_unit')} />
        </Field>
        <Field label={t('listings.availableFrom')} error={errors.available_from?.message} htmlFor="l-from">
          <input id="l-from" type="date" className="input" {...form.register('available_from')} />
        </Field>
      </div>
      <Field label={`${t('listings.description')} (${t('common.optional')})`} htmlFor="l-desc">
        <textarea id="l-desc" className="input" rows={2} {...form.register('description')} />
      </Field>
      <div className="space-y-2">
        <p className="text-sm font-medium">{t('listings.location')}</p>
        <p className="text-sm text-muted">{t('listings.mapHint')}</p>
        <MapView
          points={point ? [{ id: 'new', lat: toLatLng(point)[0], lng: toLatLng(point)[1] }] : []}
          center={point ? toLatLng(point) : undefined}
          onPick={(lat, lng) => {
            setPoint(toGeoPoint(lat, lng))
            setPointError(false)
          }}
        />
        {point && <p className="text-sm text-muted">{t('listings.pointSet', { point: formatPoint(point) })}</p>}
        {pointError && <p role="alert" className="text-sm text-red-700">{t('listings.pointMissing')}</p>}
      </div>
      <div className="flex flex-wrap gap-2">
        <button className="btn bg-kisanmandi" disabled={save.isPending}>
          {save.isPending ? t('common.saving') : t('common.save')}
        </button>
        <button type="button" className="btn btn-outline" onClick={onDone}>{t('common.cancel')}</button>
      </div>
      <ErrorList error={save.error} />
    </form>
  )
}
