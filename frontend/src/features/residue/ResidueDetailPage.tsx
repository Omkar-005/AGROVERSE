import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { PageHeader } from '../../components/PageHeader'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Sheet } from '../../components/ui/Sheet'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { ErrorState } from '../../components/ui/States'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { dateOnly, qty } from '../../lib/format'
import { cropName, unitName } from '../market/units'
import type { Batch, Trace } from './types'

function DeclareSheet({ batch, onClose }: { batch: Batch; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [q, setQ] = useState(batch.quantity ?? '')
  const [unit, setUnit] = useState(batch.unit ?? 'tonne')
  const save = useMutation({
    mutationFn: () => api(`/residue/batches/${batch.id}/declare-quantity/`, { method: 'POST', body: { quantity: q, unit } }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['residue'] }); toast(t('residue.saved')); onClose() },
  })
  return (
    <Sheet open title={t('residue.declare')} onClose={onClose}>
      <div className="space-y-4">
        <p className="muted">{t('residue.declareHint')}</p>
        <Field label={t('residue.quantity')} htmlFor="d-q"><input id="d-q" className="input" inputMode="decimal" value={q} onChange={(e) => setQ(e.target.value)} /></Field>
        <Field label={t('plans.unit')} htmlFor="d-u">
          <select id="d-u" className="input" value={unit} onChange={(e) => setUnit(e.target.value)}>
            {['tonne', 'quintal', 'kg'].map((u) => <option key={u} value={u}>{unitName(t, u)}</option>)}
          </select>
        </Field>
        <ErrorList error={save.error} />
        <Button variant="accent" icon="check" block disabled={!(Number(q) > 0)} loading={save.isPending} onClick={() => save.mutate()}>{t('residue.save')}</Button>
      </div>
    </Sheet>
  )
}

export function ResidueDetailPage() {
  const { id = '' } = useParams()
  const { t, i18n } = useTranslation()
  const [declaring, setDeclaring] = useState(false)
  const batch = useQuery({ queryKey: ['residue', id], queryFn: () => api<Batch>(`/residue/batches/${id}/`) })
  const trace = useQuery({ queryKey: ['residue', id, 'trace'], queryFn: () => api<Trace>(`/residue/batches/${id}/trace/`) })
  const b = batch.data
  const tr = trace.data
  return (
    <div className="space-y-4">
      <PageHeader title={t('residue.title')} />
      {(batch.isLoading || trace.isLoading) && <SkeletonCards />}
      {batch.isError && <ErrorState error={batch.error} onRetry={() => void batch.refetch()} />}
      {b && (
        <Card className="space-y-2">
          <h2 className="text-xl">{cropName(t, b.crop)}</h2>
          <p className="font-semibold">{b.quantity ? `${qty(b.quantity)} ${unitName(t, b.unit ?? '')}` : t('residue.toDeclare')}</p>
        </Card>
      )}
      {tr && (
        <>
          <h3 className="text-lg font-bold">{t('residue.cameFrom')}</h3>
          <Card className="space-y-1">
            <p className="font-semibold">{t('residue.harvestOperation')}</p>
            <p>{tr.harvest_operation.plan_name || cropName(t, tr.harvest_operation.crop)}</p>
            <p className="text-sm muted">{t('residue.harvestedOn', { date: dateOnly(tr.harvest_operation.completed_on, i18n.language) })}</p>
            <Link to={`/plans/${tr.harvest_operation.plan_id}`} className="btn btn-outline mt-2 w-full">{t('residue.openPlan')}</Link>
          </Card>
          <ul className="space-y-2">
            {tr.farms.map((f) => (
              <li key={f.farm_id} className="flex justify-between gap-3 rounded-[var(--radius-control)] border border-line p-3 font-semibold">
                <span>{f.name}</span>
                <span>{qty(f.harvested_quantity)} {unitName(t, f.unit)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {b && b.suggested_vehicles.length > 0 && (
        <>
          <h3 className="text-lg font-bold">{t('residue.vehicles')}</h3>
          <ul className="space-y-2">
            {b.suggested_vehicles.map((v) => (
              <li key={v.resource_id} className="rounded-[var(--radius-control)] border border-line p-3 font-semibold">
                {v.name}{v.distance_km !== null && <span className="muted"> · {t('equipment.kmAway', { km: v.distance_km })}</span>}
              </li>
            ))}
          </ul>
        </>
      )}
      {b && <Button variant="accent" icon="check" block onClick={() => setDeclaring(true)}>{t('residue.declare')}</Button>}
      {declaring && b && <DeclareSheet batch={b} onClose={() => setDeclaring(false)} />}
    </div>
  )
}
