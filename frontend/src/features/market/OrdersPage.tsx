import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { MarketTabs } from '../../components/MarketTabs'
import { PageHeader } from '../../components/PageHeader'
import { Pager } from '../../components/Pager'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { api } from '../../lib/api'
import type { Page } from '../../lib/types'
import { OrderCard } from './OrderCard'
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
      <PageHeader title={t('orders.title')} />
      <MarketTabs />
      {orders.isLoading && <SkeletonCards />}
      {orders.isError && <ErrorState error={orders.error} onRetry={() => void orders.refetch()} />}
      {orders.isSuccess && rows.length === 0 && <EmptyState title={t('orders.empty')} hint={t('orders.emptyHint')} />}
      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">{rows.map((o) => <OrderCard key={o.id} order={o} />)}</ul>
      <Pager page={page} data={orders.data} onChange={setPage} />
    </div>
  )
}
