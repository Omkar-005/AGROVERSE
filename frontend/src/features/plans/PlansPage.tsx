import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PageHeader } from '../../components/PageHeader'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { useDraft } from '../../lib/draft'
import { dateOnly } from '../../lib/format'
import type { Page } from '../../lib/types'
import { EquipmentTabs } from '../equipment/EquipmentTabs'
import type { Crop } from '../market/types'
import { cropName } from '../market/units'
import type { Plan } from './types'

function NewPlanSheet({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [d, setD, clear] = useDraft('plan.new', { crop: 'onion', name: '', harvest: '' })
  const key = useRef(crypto.randomUUID())
  const crops = useQuery({ queryKey: ['crops'], queryFn: () => api<Crop[]>('/market/crops/'), staleTime: Infinity })
  const create = useMutation({
    mutationFn: () =>
      api<Plan>('/plans/', { method: 'POST', idempotencyKey: key.current, body: { crop: d.crop, name: d.name, harvest_date: d.harvest } }),
    onSuccess: () => {
      clear(); key.current = crypto.randomUUID()
      void qc.invalidateQueries({ queryKey: ['plans'] })
      toast(t('plans.created')); onClose()
    },
  })
  return (
    <Sheet open title={t('plans.new')} onClose={onClose}>
      <div className="space-y-4">
        <Field label={t('plans.crop')} htmlFor="p-crop">
          <select id="p-crop" className="input" value={d.crop} onChange={(e) => setD({ ...d, crop: e.target.value })}>
            {(crops.data ?? []).map((c) => <option key={c.code} value={c.code}>{cropName(t, c.code)}</option>)}
          </select>
        </Field>
        <Field label={t('plans.name')} htmlFor="p-name"><input id="p-name" className="input" maxLength={120} value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} /></Field>
        <Field label={t('plans.harvestDate')} htmlFor="p-date"><input id="p-date" type="date" className="input" value={d.harvest} onChange={(e) => setD({ ...d, harvest: e.target.value })} /></Field>
        <ErrorList error={create.error} />
        <Button variant="accent" icon="check" block disabled={!d.harvest} loading={create.isPending} onClick={() => create.mutate()}>{t('plans.save')}</Button>
      </div>
    </Sheet>
  )
}

export function PlansPage() {
  const { t, i18n } = useTranslation()
  const [adding, setAdding] = useState(false)
  const list = useQuery({ queryKey: ['plans'], queryFn: () => api<Page<Plan>>('/plans/') })
  const rows = list.data?.results ?? []
  return (
    <div className="space-y-4">
      <PageHeader title={t('equipment.title')} />
      <EquipmentTabs />
      {list.isLoading && <SkeletonCards />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.isSuccess && rows.length === 0 && <EmptyState title={t('plans.empty')} hint={t('plans.emptyHint')} />}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {rows.map((p) => {
          const flagged = p.bookings.filter((b) => b.needs_reconfirmation).length
          return (
            <Card as="li" key={p.id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h2 className="text-xl">{p.name || cropName(t, p.crop)}<DemoBadge show={p.is_demo_data} /></h2>
                {flagged > 0 && <StatusPill tone="err">{t('plans.flagged', { count: flagged })}</StatusPill>}
              </div>
              <p className="font-semibold">{t('plans.harvestOn', { date: p.harvest_date ? dateOnly(p.harvest_date, i18n.language) : t('plans.noDate') })}</p>
              <p className="text-sm muted">{t('plans.counts', { bookings: p.bookings.length, orders: p.commitments.length })}</p>
              <Link to={`/plans/${p.id}`} className="btn btn-outline w-full">{t('plans.open')}</Link>
            </Card>
          )
        })}
      </ul>
      <Button variant="accent" icon="plus" block onClick={() => setAdding(true)}>{t('plans.new')}</Button>
      {adding && <NewPlanSheet onClose={() => setAdding(false)} />}
    </div>
  )
}
