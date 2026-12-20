import { GradeHelp, GradeOptions } from '../../components/GradeHelp'
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { MarketTabs } from '../../components/MarketTabs'
import { PageHeader } from '../../components/PageHeader'
import { PinPicker } from '../../components/PinPicker'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Icon } from '../../components/ui/Icon'
import { Sheet } from '../../components/ui/Sheet'
import { Skeleton, SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import type { GeoPoint, Page, Unit } from '../../lib/types'
import { OfferSheet, OrderSheet } from './TradeSheets'
import type { Crop, Explanation, Listing, Match, Requirement } from './types'
import { cropName, unitName } from './units'
import { dateOnly, money, qty } from '../../lib/format'

const GOOD = /\.(within|full|ontime|ok)$/
const BAD = /\.(over|partial|late|below)$/

/** Render the server's {key, params, text}: translate by key, fall back to the server's English text. */
export function Reason({ e }: { e: Explanation }) {
  const { t } = useTranslation()
  const tone = GOOD.test(e.key) ? 'good' : BAD.test(e.key) ? 'bad' : 'neutral'
  return (
    <li className="flex items-start gap-2">
      <Icon
        name={tone === 'good' ? 'check' : tone === 'bad' ? 'alert' : 'pin'}
        size={20}
        className={tone === 'good' ? 'text-field' : tone === 'bad' ? 'text-chilli' : 'text-sky'}
      />
      <span>{t(e.key, { ...e.params, defaultValue: e.text })}</span>
    </li>
  )
}

function Matches({ req }: { req: Requirement }) {
  const { t } = useTranslation()
  const [ordering, setOrdering] = useState<Listing | null>(null)
  const [offering, setOffering] = useState<Listing | null>(null)
  const matches = useQuery({
    queryKey: ['matches', req.id],
    queryFn: () => api<Match[]>(`/market/requirements/${req.id}/matches/`),
  })
  if (matches.isLoading) return <Skeleton className="h-24 w-full" />
  if (matches.isError) return <ErrorState error={matches.error} onRetry={() => void matches.refetch()} />
  if (!matches.data?.length)
    return <EmptyState title={t('requirements.noMatches')} hint={t('requirements.noMatchesHint')} />
  return (
    <div className="space-y-3">
      <p className="muted">{t('requirements.matchNote')}</p>
      {matches.data.map((m) => (
        <div key={m.listing.id} className="space-y-2 rounded-[var(--radius-control)] border-2 border-line p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-lg font-bold">
              {cropName(t, m.listing.crop)} · ₹{money(m.listing.price_per_unit)}/{unitName(t, m.listing.unit)}
            </p>
            <StatusPill tone={m.score >= 70 ? 'ok' : m.score >= 40 ? 'warn' : 'neutral'} icon="target">
              {t('requirements.score', { n: Math.round(m.score) })}
            </StatusPill>
          </div>
          <div className="h-2.5 overflow-hidden rounded-full bg-[#EFE9D8]" aria-hidden="true">
            <div className="h-full rounded-full bg-field" style={{ width: `${Math.min(100, Math.max(0, m.score))}%` }} />
          </div>
          <p className="text-sm muted">
            {m.listing.farmer_name} ·{' '}
            {t('listings.availableQty', { qty: qty(m.listing.available_quantity), unit: unitName(t, m.listing.unit) })}
          </p>
          <h3 className="text-base text-soil">{t('requirements.why')}</h3>
          <ul className="space-y-1">
            {m.explanations.map((e) => (
              <Reason key={e.key} e={e} />
            ))}
          </ul>
          <div className="grid gap-2 sm:grid-cols-2">
            <Button variant="accent" icon="receipt" onClick={() => setOrdering(m.listing)}>
              {t('listings.placeOrder')}
            </Button>
            <Button variant="secondary" icon="swap" onClick={() => setOffering(m.listing)}>
              {t('offers.make')}
            </Button>
          </div>
        </div>
      ))}
      <OrderSheet key={ordering?.id ?? 'o'} listing={ordering} onClose={() => setOrdering(null)} />
      <OfferSheet key={offering?.id ?? 'f'} listing={offering} onClose={() => setOffering(null)} />
    </div>
  )
}

const num = (v: string) => v.trim() !== '' && Number(v) > 0
const schema = z.object({
  crop: z.string().min(1, 'validation.required'),
  quantity: z.string().refine(num, 'validation.positive'),
  unit: z.string().min(1, 'validation.required'),
  max_price_per_unit: z.string().refine(num, 'validation.positive'),
  min_grade: z.enum(['A', 'B', 'C']),
  needed_by: z.string().min(1, 'validation.required'),
  radius_km: z.string().refine(num, 'validation.positive'),
})
type Form = z.infer<typeof schema>

function RequirementForm({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [point, setPoint] = useState<GeoPoint | null>(null)
  const [sheet, setSheet] = useState(false)
  const crops = useQuery({ queryKey: ['crops'], queryFn: () => api<Crop[]>('/market/crops/'), staleTime: Infinity })
  const units = useQuery({ queryKey: ['units'], queryFn: () => api<Unit[]>('/units/'), staleTime: Infinity })
  const form = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: {
      crop: '', quantity: '', unit: 'quintal', max_price_per_unit: '', min_grade: 'C', needed_by: '', radius_km: '100',
    },
  })
  const { errors } = form.formState
  const save = useMutation({
    mutationFn: (v: Form) =>
      api('/market/requirements/', { method: 'POST', body: { ...v, radius_km: Number(v.radius_km), location: point } }),
    onSuccess: () => {
      toast(t('requirements.saved'))
      void qc.invalidateQueries({ queryKey: ['requirements'] })
      onDone()
    },
  })
  return (
    <>
      <PinPicker
        title={t('requirements.pinTitle')}
        hint={t('requirements.pinHint')}
        point={point}
        onPoint={setPoint}
        onNext={() => setSheet(true)}
        onCancel={onDone}
      />
      <Sheet open={sheet} title={t('requirements.add')} onClose={() => setSheet(false)}>
        <form className="space-y-4" noValidate onSubmit={form.handleSubmit((v) => point && save.mutate(v))}>
          <Field label={t('listings.crop')} error={errors.crop?.message} htmlFor="r-crop">
            <select id="r-crop" className="input" {...form.register('crop')}>
              <option value="">—</option>
              {(crops.data ?? []).map((c) => (
                <option key={c.code} value={c.code}>
                  {cropName(t, c.code)}
                </option>
              ))}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('listings.quantity')} error={errors.quantity?.message} htmlFor="r-qty">
              <input id="r-qty" className="input" inputMode="decimal" {...form.register('quantity')} />
            </Field>
            <Field label={t('listings.unit')} htmlFor="r-unit">
              <select id="r-unit" className="input" {...form.register('unit')}>
                {(units.data ?? [])
                  .filter((u) => u.dimension === 'mass')
                  .map((u) => (
                    <option key={u.code} value={u.code}>
                      {t(`units.${u.code}`, { defaultValue: u.name })}
                    </option>
                  ))}
              </select>
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('requirements.maxPrice')} error={errors.max_price_per_unit?.message} htmlFor="r-price">
              <input id="r-price" className="input" inputMode="decimal" {...form.register('max_price_per_unit')} />
            </Field>
            <Field label={t('requirements.minGrade')} htmlFor="r-grade">
              <select id="r-grade" className="input" aria-describedby="r-grade-help" {...form.register('min_grade')}>
                <GradeOptions />
              </select>
            </Field>
          </div>
          <GradeHelp id="r-grade-help" />
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('requirements.neededBy')} error={errors.needed_by?.message} htmlFor="r-by">
              <input id="r-by" type="date" className="input" {...form.register('needed_by')} />
            </Field>
            <Field label={t('requirements.radius')} error={errors.radius_km?.message} htmlFor="r-rad">
              <input id="r-rad" className="input" inputMode="numeric" {...form.register('radius_km')} />
            </Field>
          </div>
          <ErrorList error={save.error} />
          <div className="grid gap-2 sm:grid-cols-2">
            <Button type="submit" variant="accent" icon="check" loading={save.isPending}>
              {t('common.save')}
            </Button>
            <Button variant="secondary" onClick={() => setSheet(false)}>
              {t('farms.back')}
            </Button>
          </div>
        </form>
      </Sheet>
    </>
  )
}

export function RequirementsPage() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [page] = useState(1)
  const [adding, setAdding] = useState(false)
  const [showing, setShowing] = useState<string | null>(null)
  const reqs = useQuery({
    queryKey: ['requirements', page],
    queryFn: () => api<Page<Requirement>>(`/market/requirements/?page=${page}`),
  })
  const cancel = useMutation({
    mutationFn: (id: string) => api(`/market/requirements/${id}/cancel/`, { method: 'POST' }),
    onSuccess: () => {
      toast(t('requirements.cancelled'))
      return qc.invalidateQueries({ queryKey: ['requirements'] })
    },
  })
  const rows = reqs.data?.results ?? []
  if (adding)
    return (
      <div className="space-y-4">
        <PageHeader title={t('requirements.title')} />
        <RequirementForm onDone={() => setAdding(false)} />
      </div>
    )
  const addBtn = (
    <Button variant="accent" icon="plus" onClick={() => setAdding(true)}>
      {t('requirements.add')}
    </Button>
  )
  return (
    <div className="space-y-4">
      <PageHeader title={t('requirements.title')} action={addBtn} thumbAction />
      <MarketTabs />
      <p className="muted">{t('requirements.explain')}</p>
      {reqs.isLoading && <SkeletonCards />}
      {reqs.isError && <ErrorState error={reqs.error} onRetry={() => void reqs.refetch()} />}
      {reqs.isSuccess && rows.length === 0 && (
        <EmptyState title={t('requirements.empty')} hint={t('requirements.emptyHint')} action={addBtn} />
      )}
      <ul className="space-y-3">
        {rows.map((r) => (
          <Card as="li" key={r.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="text-xl">
                {cropName(t, r.crop)} · {qty(r.quantity)} {unitName(t, r.unit)}
                <DemoBadge show={r.is_demo_data} />
              </h2>
              <StatusPill tone={r.status === 'open' ? 'warn' : r.status === 'fulfilled' ? 'ok' : 'neutral'}>
                {t('requirements.status.' + r.status)}
              </StatusPill>
            </div>
            <p className="muted">
              {t('requirements.summary', {
                price: money(r.max_price_per_unit), grade: r.min_grade, date: dateOnly(r.needed_by, i18n.language), km: r.radius_km,
              })}
            </p>
            {r.status === 'open' && (
              <div className="grid gap-2 sm:grid-cols-2">
                <Button variant="accent" icon="target" onClick={() => setShowing(showing === r.id ? null : r.id)}>
                  {showing === r.id ? t('requirements.hide') : t('requirements.seeMatches')}
                </Button>
                <Button
                  variant="secondary"
                  className="!border-chilli !text-chilli"
                  loading={cancel.isPending}
                  onClick={() => cancel.mutate(r.id)}
                >
                  {t('requirements.cancel')}
                </Button>
              </div>
            )}
            {showing === r.id && <Matches req={r} />}
          </Card>
        ))}
      </ul>
      <ErrorList error={cancel.error} />
    </div>
  )
}
