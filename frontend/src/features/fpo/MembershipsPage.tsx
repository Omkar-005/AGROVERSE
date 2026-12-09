import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { Pager } from '../../components/Pager'
import { api } from '../../lib/api'
import type { Membership, Page } from '../../lib/types'
import { consentState } from './FpoPage'

function Row({ m }: { m: Membership }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const [scope, setScope] = useState<'read' | 'manage'>(m.scope)
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ['memberships'] })
    void qc.invalidateQueries({ queryKey: ['farms'] })
  }
  const grant = useMutation({
    mutationFn: () => api(`/memberships/${m.id}/grant-consent/`, { method: 'POST', body: { scope } }),
    onSuccess: refresh,
  })
  const revoke = useMutation({
    mutationFn: () => api(`/memberships/${m.id}/revoke-consent/`, { method: 'POST' }),
    onSuccess: refresh,
  })
  const state = consentState(m)
  return (
    <li className="card space-y-2">
      <p className="font-semibold">
        {m.fpo_name}
        <DemoBadge show={m.is_demo_data} />
      </p>
      <p className="text-sm">{t(`memberships.${state}`)}</p>
      {m.consent_granted ? (
        <>
          <p className="text-sm text-muted">{t(`memberships.scopeLabel.${m.scope}`)}</p>
          <button className="btn btn-outline text-red-700" disabled={revoke.isPending} onClick={() => revoke.mutate()}>
            {t('memberships.revoke')}
          </button>
        </>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label={t('memberships.scope')}
            className="input w-auto"
            value={scope}
            onChange={(e) => setScope(e.target.value as 'read' | 'manage')}
          >
            <option value="read">{t('memberships.scopeLabel.read')}</option>
            <option value="manage">{t('memberships.scopeLabel.manage')}</option>
          </select>
          <button className="btn bg-kisanmandi" disabled={grant.isPending} onClick={() => grant.mutate()}>
            {t('memberships.grant')}
          </button>
        </div>
      )}
      <ErrorList error={grant.error ?? revoke.error} />
    </li>
  )
}

export function MembershipsPage() {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const q = useQuery({
    queryKey: ['memberships', page],
    queryFn: () => api<Page<Membership>>(`/memberships/?page=${page}`),
    placeholderData: (prev) => prev,
  })
  const rows = q.data?.results ?? []
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">{t('memberships.title')}</h2>
      <p className="text-sm text-muted">{t('memberships.explain')}</p>
      {q.isLoading && <p>{t('common.loading')}</p>}
      <ErrorList error={q.error} />
      {q.isSuccess && rows.length === 0 && <p className="text-muted">{t('memberships.empty')}</p>}
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {rows.map((m) => (
          <Row key={m.id} m={m} />
        ))}
      </ul>
      <Pager page={page} data={q.data} onChange={setPage} />
    </div>
  )
}
