import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { ErrorList } from '../../components/ErrorList'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Sheet } from '../../components/ui/Sheet'
import { useToast } from '../../components/ui/Toast'
import { Field } from '../../components/Field'
import { MapView } from '../../components/LazyMap'
import { api } from '../../lib/api'
import { formatPoint, toGeoPoint, toLatLng } from '../../lib/geo'
import type { Farm, GeoPoint, Unit } from '../../lib/types'

const schema = z
  .object({
    name: z.string().trim().min(1, 'validation.required'),
    area: z.string().trim().refine((v) => v === '' || Number(v) > 0, 'validation.positive'),
    area_unit: z.string(),
    irrigation_source: z.string(),
  })
  .refine((v) => v.area === '' || v.area_unit !== '', {
    path: ['area_unit'],
    message: 'validation.areaUnit',
  })
type Form = z.infer<typeof schema>

const IRRIGATION = ['drip', 'canal', 'well', 'borewell', 'rainfed'] as const

export function FarmForm({ farm, onDone }: { farm?: Farm; onDone: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const units = useQuery({ queryKey: ['units'], queryFn: () => api<Unit[]>('/units/'), staleTime: Infinity })
  const [point, setPoint] = useState<GeoPoint | null>(farm?.location ?? null)
  const [sheet, setSheet] = useState(false)
  const toast = useToast()
  const form = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: farm?.name ?? '',
      area: farm?.area ?? '',
      area_unit: farm?.area_unit ?? 'acre',
      irrigation_source: farm?.irrigation_source ?? '',
    },
  })
  const { errors } = form.formState

  const save = useMutation({
    mutationFn: (v: Form) => {
      const body = {
        name: v.name,
        location: point,
        area: v.area === '' ? null : v.area,
        area_unit: v.area === '' ? null : v.area_unit,
        irrigation_source: v.irrigation_source,
      }
      return farm
        ? api<Farm>(`/farms/${farm.id}/`, { method: 'PATCH', body })
        : api<Farm>('/farms/', { method: 'POST', body })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['farms'] })
      toast(t('farms.saved'))
      onDone()
    },
  })

  function submit(v: Form) {
    if (point) save.mutate(v)
  }

  return (
    <>
      <Card as="section" className="space-y-3">
        <h2 className="text-xl text-field">{farm ? t('farms.moveTitle') : t('farms.pinTitle')}</h2>
        <p className="muted">{t('farms.mapHint')}</p>
        <MapView
          heightClass="h-80"
          points={point ? [{ id: 'new', lat: toLatLng(point)[0], lng: toLatLng(point)[1] }] : []}
          center={point ? toLatLng(point) : undefined}
          onPick={(lat, lng) => setPoint(toGeoPoint(lat, lng))}
        />
        <p role="status" className={point ? 'font-semibold text-field' : 'muted'}>
          {point ? t('farms.pointSet', { point: formatPoint(point) }) : t('farms.pointMissing')}
        </p>
        <div className="grid gap-2 sm:grid-cols-2">
          <Button variant="accent" icon="chevron" disabled={!point} onClick={() => setSheet(true)}>{t('farms.next')}</Button>
          <Button variant="secondary" onClick={onDone}>{t('common.cancel')}</Button>
        </div>
      </Card>

      <Sheet open={sheet} title={farm ? t('farms.edit') : t('farms.add')} onClose={() => setSheet(false)}>
        <form className="space-y-4" onSubmit={form.handleSubmit(submit)} noValidate>
          <Field label={t('farms.name')} error={errors.name?.message} htmlFor="f-name">
            <input id="f-name" className="input" aria-invalid={!!errors.name} {...form.register('name')} />
          </Field>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label={`${t('farms.area')} (${t('common.optional')})`} error={errors.area?.message} htmlFor="f-area">
              <input id="f-area" className="input" inputMode="decimal" {...form.register('area')} />
            </Field>
            <Field label={t('farms.unit')} error={errors.area_unit?.message} htmlFor="f-unit">
              <select id="f-unit" className="input" {...form.register('area_unit')}>
                {(units.data ?? []).filter((u) => u.dimension === 'area').map((u) => (
                  <option key={u.code} value={u.code}>{u.name}</option>
                ))}
              </select>
            </Field>
          </div>
          <Field label={t('farms.irrigation')} htmlFor="f-irr">
            <select id="f-irr" className="input" {...form.register('irrigation_source')}>
              <option value="">{t('farms.irrigationNone')}</option>
              {IRRIGATION.map((k) => (
                <option key={k} value={k}>{t(`farms.irrigationOptions.${k}`)}</option>
              ))}
            </select>
          </Field>
          <ErrorList error={save.error} />
          <div className="grid gap-2 sm:grid-cols-2">
            <Button type="submit" variant="accent" icon="check" loading={save.isPending}>{t('common.save')}</Button>
            <Button variant="secondary" onClick={() => setSheet(false)}>{t('farms.back')}</Button>
          </div>
        </form>
      </Sheet>
    </>
  )
}
