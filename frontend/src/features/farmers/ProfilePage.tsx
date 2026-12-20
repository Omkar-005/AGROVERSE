import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PhoneHint } from '../../components/PhoneHint'
import { api } from '../../lib/api'
import type { FarmerProfile, Unit } from '../../lib/types'

const schema = z
  .object({
    name: z.string().trim().min(1, 'validation.name'),
    village: z.string().trim(),
    district: z.string().trim(),
    land_area: z
      .string()
      .trim()
      .refine((v) => v === '' || Number(v) > 0, 'validation.positive'),
    land_area_unit: z.string(),
    operational_area: z
      .string()
      .trim()
      .refine((v) => v === '' || Number(v) > 0, 'validation.positive'),
    operational_area_unit: z.string(),
    contact_phone: z
      .string()
      .trim()
      .refine((v) => v === '' || /^(\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}$/.test(v), 'validation.phone'),
  })
  .refine((v) => v.land_area === '' || v.land_area_unit !== '', {
    path: ['land_area_unit'],
    message: 'validation.areaUnit',
  })
  .refine((v) => v.operational_area === '' || v.operational_area_unit !== '', {
    path: ['operational_area_unit'],
    message: 'validation.areaUnit',
  })
type Form = z.infer<typeof schema>

export function ProfilePage() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const profile = useQuery({ queryKey: ['farmer-me'], queryFn: () => api<FarmerProfile>('/farmers/me/') })
  const units = useQuery({ queryKey: ['units'], queryFn: () => api<Unit[]>('/units/'), staleTime: Infinity })
  const form = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: '', village: '', district: '', land_area: '', land_area_unit: '',
      operational_area: '', operational_area_unit: '', contact_phone: '',
    },
  })

  useEffect(() => {
    const p = profile.data
    if (p)
      form.reset({
        name: p.name,
        village: p.village,
        district: p.district,
        land_area: p.land_area ?? '',
        land_area_unit: p.land_area_unit ?? '',
        operational_area: p.operational_area ?? '',
        operational_area_unit: p.operational_area_unit ?? '',
        contact_phone: p.contact_phone ?? '',
      })
  }, [profile.data, form])

  const save = useMutation({
    mutationFn: (v: Form) =>
      api<FarmerProfile>('/farmers/me/', {
        method: 'PATCH',
        body: {
          name: v.name,
          village: v.village,
          district: v.district,
          land_area: v.land_area === '' ? null : v.land_area,
          land_area_unit: v.land_area === '' ? null : v.land_area_unit,
          operational_area: v.operational_area === '' ? null : v.operational_area,
          operational_area_unit: v.operational_area === '' ? null : v.operational_area_unit,
          contact_phone: v.contact_phone,
        },
      }),
    onSuccess: (p) => {
      qc.setQueryData(['farmer-me'], p)
      void qc.invalidateQueries({ queryKey: ['schemes'] })
      void qc.invalidateQueries({ queryKey: ['me'] })
    },
  })
  const { errors } = form.formState

  if (profile.isLoading) return <p>{t('common.loading')}</p>
  if (profile.isError) return <ErrorList error={profile.error} />

  return (
    <div className="max-w-xl space-y-6">
    <section className="card space-y-4">
      <h2 className="text-xl font-semibold">
        {t('profile.title')}
        <DemoBadge show={!!profile.data?.is_demo_data} />
      </h2>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => save.mutate(v))} noValidate>
        <Field label={t('profile.name')} error={errors.name?.message} htmlFor="p-name">
          <input id="p-name" className="input" {...form.register('name')} />
        </Field>
        <Field label={t('profile.village')} htmlFor="p-village">
          <input id="p-village" className="input" {...form.register('village')} />
        </Field>
        <Field label={t('profile.district')} htmlFor="p-district">
          <input id="p-district" className="input" {...form.register('district')} />
        </Field>
        <Field label={t('profile.contactPhone')} error={errors.contact_phone?.message} htmlFor="p-phone">
          <input id="p-phone" className="input" type="tel" inputMode="tel" autoComplete="tel" placeholder="98765 43210" {...form.register('contact_phone')} />
          <PhoneHint className="mt-1" />
        </Field>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label={t('profile.landArea')} error={errors.land_area?.message} htmlFor="p-area">
            <input id="p-area" className="input" inputMode="decimal" {...form.register('land_area')} />
          </Field>
          <Field label={t('profile.unit')} error={errors.land_area_unit?.message} htmlFor="p-unit">
            <select id="p-unit" className="input" {...form.register('land_area_unit')}>
              <option value="">{t('common.none')}</option>
              {(units.data ?? []).filter((u) => u.dimension === 'area').map((u) => (
                <option key={u.code} value={u.code}>{u.name}</option>
              ))}
            </select>
          </Field>
        </div>
        {/* Government size limits are on the OPERATIONAL holding, not on owned land, so the
            scheme rules ask for this separately and stay "unknown" until it is given. */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field
            label={t('profile.operationalArea')}
            error={errors.operational_area?.message}
            htmlFor="p-op-area"
          >
            <input
              id="p-op-area"
              className="input"
              inputMode="decimal"
              {...form.register('operational_area')}
            />
          </Field>
          <Field
            label={t('profile.unit')}
            error={errors.operational_area_unit?.message}
            htmlFor="p-op-unit"
          >
            <select id="p-op-unit" className="input" {...form.register('operational_area_unit')}>
              <option value="">{t('common.none')}</option>
              {(units.data ?? []).filter((u) => u.dimension === 'area').map((u) => (
                <option key={u.code} value={u.code}>{u.name}</option>
              ))}
            </select>
          </Field>
        </div>
        <p className="text-sm muted">{t('profile.operationalAreaHint')}</p>
        <button className="btn" disabled={save.isPending}>
          {save.isPending ? t('common.saving') : t('common.save')}
        </button>
        {save.isSuccess && <p role="status" className="text-sm text-kisanmandi">{t('profile.saved')}</p>}
        <ErrorList error={save.error} />
      </form>
    </section>
    </div>
  )
}
