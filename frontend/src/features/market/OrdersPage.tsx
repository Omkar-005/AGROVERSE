import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { DemoBadge } from '../../components/DemoBadge'
import { ErrorList } from '../../components/ErrorList'
import { Pager } from '../../components/Pager'
import { api } from '../../lib/api'
import type { Page } from '../../lib/types'
import type { Order } from './types'

export function OrdersPage() {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const orders = useQuery({
    queryKey: ['orders', page],
    queryFn: () => api<Page<Order>>(`/market/orders/?page=${page}`),
    placeholderData: (prev) => prev,
  })
  const rows = orders.data?.results ?? []
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">{t('orders.title')}</h2>
      {orders.isLoading && <p>{t('common.loading')}</p>}
      <ErrorList error={orders.error} />
      {orders.isSuccess && rows.length === 0 && <p className="text-muted">{t('orders.empty')}</p>}
      <ul className="space-y-3">
        {rows.map((o) => (
          <li key={o.id} className="card flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="font-semibold">
                {o.lines.map((l) => t(`crops.${l.crop}`, l.crop)).join(', ')}
                <DemoBadge show={o.is_demo_data} />
              </p>
              <p className="text-sm text-muted">{t('orders.buyer')}: {o.buyer_name}</p>
              <p className="text-sm">{t('orders.total')}: ₹{o.total_amount} · {t('orders.statusName.' + o.status)}</p>
            </div>
            <Link className="btn btn-outline" to={`/orders/${o.id}`}>{t('orders.view')}</Link>
          </li>
        ))}
      </ul>
      <Pager page={page} data={orders.data} onChange={setPage} />
    </div>
  )
}
