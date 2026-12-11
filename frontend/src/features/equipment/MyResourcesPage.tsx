import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PageHeader } from '../../components/PageHeader'
import { MapView } from '../../components/LazyMap'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useDraft } from '../../lib/draft'
import { dateTime, fromLocalInput, money, qty } from '../../lib/format'
import { toGeoPoint, toLatLng } from '../../lib/geo'
import type { GeoPoint, Page } from '../../lib/types'
import { EquipmentTabs } from './EquipmentTabs'
import type { Category, Resource, Window } from './types'

const EMPTY = { category: 'tractor', name: '', rate: '', rate_unit: 'hour', capacity: '', lat: '', lng: '' }

/** Add-resource sheet in three short steps: what, price, where (tap the map; coordinates are not typed). */
export function ResourceSheet({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const [step, setStep] = useState(1)
  const [d, setD, clear] = useDraft('resource.new', EMPTY)
  const key = useRef(crypto.randomUUID())
  const cats = useQuery({ queryKey: ['resource-categories'], queryFn: () => api<Category[]>('/equipment/categories/'), staleTime: Infinity })
  const kind = cats.data?.find((c) => c.code === d.category)?.kind
  const storage = kind === 'storage' || kind === 'labour' // both have a capacity
  const crew = kind === 'labour'
  const point: GeoPoint | null = d.lat && d.lng ? toGeoPoint(Number(d.lat), Number(d.lng)) : null
  const create = useMutation({
    mutationFn: () =>
      api<Resource>('/equipment/resources/', {
        method: 'POST', idempotencyKey: key.current,
        body: {
          category: d.category, name: d.name, rate: d.rate, location: point,
          rate_unit: crew ? 'head_day' : d.rate_unit,
          ...(storage ? { capacity_quantity: d.capacity, capacity_unit: crew ? 'head' : 'tonne' } : {}),
        },
      }),
    onSuccess: () => {
      clear(); key.current = crypto.randomUUID()
      void qc.invalidateQueries({ queryKey: ['resources'] })
      toast(t('equipment.resourceAdded')); onClose()
    },
  })
  const text = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) => setD({ ...d, [k]: e.target.value })
  const stepOk = [d.name.trim() !== '' && (!storage || Number(d.capacity) > 0), Number(d.rate) >= 0 && d.rate !== '', !!point]
  return (
    <Sheet open title={t('equipment.addResource')} onClose={onClose}>
      <div className="space-y-4">
        <p className="text-sm font-semibold muted">{t('equipment.step', { n: step, total: 3 })}</p>
        {step === 1 && (
          <>
            <Field label={t('equipment.category')} htmlFor="r-cat">
              <select id="r-cat" className="input" value={d.category} onChange={(e) => setD({ ...d, category: e.target.value })}>
                {(cats.data ?? []).filter((c) => (c.kind === 'labour') === (user?.role === 'labour_provider')).map((c) => <option key={c.code} value={c.code}>{t('resourceCategories.' + c.code)}</option>)}
              </select>
            </Field>
            <Field label={t('equipment.name')} htmlFor="r-name"><input id="r-name" className="input" maxLength={120} value={d.name} onChange={text('name')} /></Field>
            {storage && (
              <Field label={crew ? t('equipment.crewSize') : t('equipment.capacityTonne')} htmlFor="r-cap">
                <input id="r-cap" className="input" inputMode={crew ? 'numeric' : 'decimal'} value={d.capacity} onChange={text('capacity')} />
              </Field>
            )}
          </>
        )}
        {step === 2 && (
          <>
            <Field label={t('equipment.rateLabel')} htmlFor="r-rate"><input id="r-rate" className="input" inputMode="decimal" value={d.rate} onChange={text('rate')} /></Field>
            {crew ? (
              <p className="font-semibold">{t('equipment.perHeadPerDay')}</p>
            ) : (
              <Field label={t('equipment.ratePer')} htmlFor="r-unit">
                <select id="r-unit" className="input" value={d.rate_unit} onChange={(e) => setD({ ...d, rate_unit: e.target.value })}>
                  <option value="hour">{t('equipment.unit.hour')}</option>
                  <option value="day">{t('equipment.unit.day')}</option>
                </select>
              </Field>
            )}
          </>
        )}
        {step === 3 && (
          <>
            <p className="muted">{t('equipment.pinHint')}</p>
            <MapView
              heightClass="h-80"
              points={point ? [{ id: 'pin', lat: toLatLng(point)[0], lng: toLatLng(point)[1] }] : []}
              center={point ? toLatLng(point) : undefined}
              onPick={(lat, lng) => setD({ ...d, lat: String(lat), lng: String(lng) })}
            />
            <p role="status" className={point ? 'font-semibold text-khetisadhan' : 'muted'}>{point ? t('equipment.pinSet') : t('equipment.pinMissing')}</p>
            <ErrorList error={create.error} />
          </>
        )}
        <div className="grid gap-3">
          {step < 3 ? (
            <Button variant="accent" icon="chevron" block disabled={!stepOk[step - 1]} onClick={() => setStep(step + 1)}>{t('farms.next')}</Button>
          ) : (
            <Button variant="accent" icon="check" block disabled={!stepOk[2]} loading={create.isPending} onClick={() => create.mutate()}>{t('equipment.save')}</Button>
          )}
          {step > 1 && <Button variant="secondary" onClick={() => setStep(step - 1)}>{t('common.back')}</Button>}
        </div>
      </div>
    </Sheet>
  )
}

function AvailabilitySheet({ resource, onClose }: { resource: Resource; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const [d, setD, clear] = useDraft(`window.${resource.id}`, { start: '', end: '' })
  const key = useRef(crypto.randomUUID())
  const list = useQuery({ queryKey: ['windows', resource.id], queryFn: () => api<Window[]>(`/equipment/resources/${resource.id}/availability/`) })
  const add = useMutation({
    mutationFn: () => api(`/equipment/resources/${resource.id}/availability/`, {
      method: 'POST', idempotencyKey: key.current, body: { starts_at: fromLocalInput(d.start), ends_at: fromLocalInput(d.end) },
    }),
    onSuccess: () => { clear(); key.current = crypto.randomUUID(); return qc.invalidateQueries({ queryKey: ['windows', resource.id] }) },
  })
  const remove = useMutation({
    mutationFn: (id: string) => api(`/equipment/availability/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['windows', resource.id] }),
  })
  const ok = d.start !== '' && d.end !== '' && new Date(d.end) > new Date(d.start)
  return (
    <Sheet open title={t('equipment.availability')} onClose={onClose}>
      <div className="space-y-4">
        <p className="muted">{t('equipment.availabilityHint')}</p>
        <ul className="space-y-2">
          {(list.data ?? []).map((w) => (
            <li key={w.id} className="flex items-center justify-between gap-2 rounded-[var(--radius-control)] border border-line p-2">
              <span className="text-sm font-semibold">{dateTime(w.starts_at, i18n.language)} → {dateTime(w.ends_at, i18n.language)}</span>
              <Button variant="ghost" className="!text-chilli" onClick={() => remove.mutate(w.id)}>{t('equipment.remove')}</Button>
            </li>
          ))}
        </ul>
        <Field label={t('equipment.from')} htmlFor="w-from"><input id="w-from" type="datetime-local" className="input" value={d.start} onChange={(e) => setD({ ...d, start: e.target.value })} /></Field>
        <Field label={t('equipment.to')} htmlFor="w-to"><input id="w-to" type="datetime-local" className="input" value={d.end} onChange={(e) => setD({ ...d, end: e.target.value })} /></Field>
        <ErrorList error={add.error} />
        <Button variant="accent" icon="plus" block disabled={!ok} loading={add.isPending} onClick={() => add.mutate()}>{t('equipment.addWindow')}</Button>
      </div>
    </Sheet>
  )
}

export function MyResourcesPage() {
  const { t } = useTranslation()
  const [adding, setAdding] = useState(false)
  const [windows, setWindows] = useState<Resource | null>(null)
  const list = useQuery({ queryKey: ['resources', 'mine'], queryFn: () => api<Page<Resource>>('/equipment/resources/?mine=1') })
  const rows = list.data?.results ?? []
  return (
    <div className="space-y-4">
      <PageHeader title={t('equipment.title')} />
      <EquipmentTabs />
      {list.isLoading && <SkeletonCards />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.isSuccess && rows.length === 0 && <EmptyState title={t('equipment.noneMine')} hint={t('equipment.noneMineHint')} />}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map((r) => (
          <Card as="li" key={r.id} className="space-y-3">
            <h2 className="text-xl">{r.name}</h2>
            <p className="muted">{t('resourceCategories.' + r.category)} · ₹{money(r.rate)} / {t('equipment.unit.' + r.rate_unit)}</p>
            {r.category_kind === 'labour' && r.capacity_quantity && <p className="font-semibold">{t('equipment.crewOf', { n: qty(r.capacity_quantity) })}</p>}
            <Button variant="secondary" icon="calendar" block onClick={() => setWindows(r)}>{t('equipment.availability')}</Button>
          </Card>
        ))}
      </ul>
      {/* Primary action in the bottom third, full width. */}
      <Button variant="accent" icon="plus" block onClick={() => setAdding(true)}>{t('equipment.addResource')}</Button>
      {adding && <ResourceSheet onClose={() => setAdding(false)} />}
      {windows && <AvailabilitySheet resource={windows} onClose={() => setWindows(null)} />}
    </div>
  )
}
