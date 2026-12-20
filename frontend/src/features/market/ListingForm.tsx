import { GradeHelp, GradeOptions } from '../../components/GradeHelp'
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PinPicker } from '../../components/PinPicker'
import { Button } from '../../components/ui/Button'
import { Sheet } from '../../components/ui/Sheet'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { reversePlaceName } from '../../lib/geocode'
import { toLatLng } from '../../lib/geo'
import type { GeoPoint, Unit } from '../../lib/types'
import type { Crop, Listing } from './types'
import { cropName } from './units'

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
  const toast = useToast()
  const crops = useQuery({ queryKey: ['crops'], queryFn: () => api<Crop[]>('/market/crops/'), staleTime: Infinity })
  const units = useQuery({ queryKey: ['units'], queryFn: () => api<Unit[]>('/units/'), staleTime: Infinity })
  const [point, setPoint] = useState<GeoPoint | null>(null)
  const [placeName, setPlaceName] = useState('')
  const [sheet, setSheet] = useState(false)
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
  // Name the chosen spot so buyers read a place, not coordinates. Best effort: no name is fine.
  useEffect(() => {
    setPlaceName('')
    if (!point) return
    const ctl = new AbortController()
    const [lat, lng] = toLatLng(point)
    void reversePlaceName(lat, lng, ctl.signal).then((n) => { if (!ctl.signal.aborted) setPlaceName(n) })
    return () => ctl.abort()
  }, [point])
  const { errors } = form.formState
  const save = useMutation({
    mutationFn: (v: Form) => api<Listing>('/market/listings/', { method: 'POST', body: { ...v, location: point, location_name: placeName } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['listings'] })
      toast(t('listings.saved'))
      onDone()
    },
  })

  return (
    <>
      <PinPicker
        title={t('listings.pinTitle')} hint={t('listings.mapHint')} point={point}
        onPoint={setPoint} onNext={() => setSheet(true)} onCancel={onDone}
      />
      <Sheet open={sheet} title={t('listings.add')} onClose={() => setSheet(false)}>
        <form className="space-y-4" noValidate onSubmit={form.handleSubmit((v) => point && save.mutate(v))}>
          <Field label={t('listings.crop')} error={errors.crop?.message} htmlFor="l-crop">
            <select id="l-crop" className="input" {...form.register('crop')}>
              <option value="">—</option>
              {(crops.data ?? []).map((c) => <option key={c.code} value={c.code}>{cropName(t, c.code)}</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('listings.quantity')} error={errors.quantity?.message} htmlFor="l-qty">
              <input id="l-qty" className="input" inputMode="decimal" {...form.register('quantity')} />
            </Field>
            <Field label={t('listings.unit')} error={errors.unit?.message} htmlFor="l-unit">
              <select id="l-unit" className="input" {...form.register('unit')}>
                {(units.data ?? []).filter((u) => u.dimension === 'mass').map((u) => (
                  <option key={u.code} value={u.code}>{t(`units.${u.code}`, { defaultValue: u.name })}</option>
                ))}
              </select>
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('listings.price')} error={errors.price_per_unit?.message} htmlFor="l-price">
              <input id="l-price" className="input" inputMode="decimal" {...form.register('price_per_unit')} />
            </Field>
            <Field label={t('listings.grade')} htmlFor="l-grade">
              <select id="l-grade" className="input" aria-describedby="l-grade-help" {...form.register('grade')}>
                <GradeOptions />
              </select>
            </Field>
          </div>
          <GradeHelp id="l-grade-help" />
          <Field label={t('listings.availableFrom')} error={errors.available_from?.message} htmlFor="l-from">
            <input id="l-from" type="date" className="input" {...form.register('available_from')} />
          </Field>
          <Field label={`${t('listings.description')} (${t('common.optional')})`} htmlFor="l-desc">
            <textarea id="l-desc" className="input py-2" rows={2} {...form.register('description')} />
          </Field>
          <p className="text-sm muted">{t('photos.needOne')}</p>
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
