import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../../components/DemoBadge'
import { LinkButton } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { HeroBackdrop } from '../../components/ui/Illustrations'
import { Icon, type IconName } from '../../components/ui/Icon'
import { Skeleton } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusPill } from '../../components/ui/StatusPill'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import type { Farm, Membership, Page } from '../../lib/types'
import { OrderCard } from '../market/OrderCard'
import type { Listing, Order } from '../market/types'
import { consentState } from '../fpo/FpoPage'
import { SchemesForYou } from '../schemes/SchemesForYou'

/** Every number on this page is a query result; none is typed in. */
function Stat({ icon, label, value, loading }: { icon: IconName; label: string; value?: number; loading: boolean }) {
  return (
    <Card className="flex items-center gap-3 !p-4">
      <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-tint-ok text-field">
        <Icon name={icon} />
      </span>
      <div className="min-w-0">
        {loading ? <Skeleton className="h-8 w-12" /> : <p className="text-3xl font-bold leading-none text-field">{value ?? '—'}</p>}
        <p className="mt-1 muted">{label}</p>
      </div>
    </Card>
  )
}

const ACTIVE = (o: Order) => o.status !== 'completed' && o.status !== 'cancelled'

function ActiveOrders({ orders }: { orders: ReturnType<typeof useOrders> }) {
  const { t } = useTranslation()
  const active = (orders.data?.results ?? []).filter(ACTIVE).slice(0, 3)
  return (
    <section className="space-y-3">
      <h2 className="text-xl text-soil">{t('home.activeOrders')}</h2>
      {orders.isLoading && <Skeleton className="h-28 w-full" />}
      {orders.isError && <ErrorState error={orders.error} onRetry={() => void orders.refetch()} />}
      {orders.isSuccess && active.length === 0 && <EmptyState title={t('home.noActive')} />}
      <ul className="grid gap-3 sm:grid-cols-2">{active.map((o) => <OrderCard key={o.id} order={o} />)}</ul>
    </section>
  )
}

const useOrders = () => useQuery({ queryKey: ['orders', 1], queryFn: () => api<Page<Order>>('/market/orders/?page=1') })

export function HomePage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const role = user?.role
  const orders = useOrders()
  const farms = useQuery({ queryKey: ['farms', 1], queryFn: () => api<Page<Farm>>('/farms/?page=1'), enabled: role !== 'agri_buyer' })
  const listings = useQuery({
    queryKey: ['listings', 1, ''], queryFn: () => api<Page<Listing>>('/market/listings/?page=1'),
  })
  const members = useQuery({
    queryKey: ['memberships', 1], queryFn: () => api<Page<Membership>>('/memberships/?page=1'), enabled: role === 'fpo',
  })

  return (
    <div className="space-y-6">
      <section className="enter relative overflow-hidden rounded-[24px] bg-field p-6 text-white shadow-[var(--shadow-raised)]">
        <HeroBackdrop />
        <div className="relative max-w-md space-y-1">
          <p className="text-lg opacity-90">{t('home.welcome')}</p>
          <h1 className="text-3xl sm:text-4xl">{user?.name || user?.username}<DemoBadge show={false} /></h1>
          <p className="opacity-90">{t(`home.tagline.${role}`, { defaultValue: t('app.tagline') })}</p>
        </div>
      </section>

      {role === 'farmer' && (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <LinkButton to="/listings?new=1" variant="accent" icon="plus" block>{t('home.createListing')}</LinkButton>
            <LinkButton to="/farms" variant="secondary" icon="sprout" block>{t('home.myFarms')}</LinkButton>
            <LinkButton to="/documents" variant="secondary" icon="file" block>{t('home.myDocuments')}</LinkButton>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Stat icon="sprout" label={t('home.stat.farms')} value={farms.data?.count} loading={farms.isLoading} />
            <Stat icon="store" label={t('home.stat.listings')} value={listings.data?.count} loading={listings.isLoading} />
            <Stat icon="receipt" label={t('home.stat.orders')} value={orders.data?.count} loading={orders.isLoading} />
          </div>
          <ActiveOrders orders={orders} />
          <SchemesForYou />
        </>
      )}

      {role === 'agri_buyer' && (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <LinkButton to="/listings" variant="accent" icon="store" block>{t('home.browse')}</LinkButton>
            <LinkButton to="/requirements" variant="secondary" icon="target" block>{t('home.postNeed')}</LinkButton>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Stat icon="store" label={t('home.stat.openListings')} value={listings.data?.count} loading={listings.isLoading} />
            <Stat icon="receipt" label={t('home.stat.orders')} value={orders.data?.count} loading={orders.isLoading} />
          </div>
          <ActiveOrders orders={orders} />
        </>
      )}

      {role === 'fpo' && (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <LinkButton to="/fpo" variant="accent" icon="users" block>{t('home.manageMembers')}</LinkButton>
            <LinkButton to="/lots" variant="secondary" icon="layers" block>{t('home.saleLots')}</LinkButton>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Stat icon="users" label={t('home.stat.members')} value={members.data?.count} loading={members.isLoading} />
            <Stat icon="sprout" label={t('home.stat.visibleFarms')} value={farms.data?.count} loading={farms.isLoading} />
            <Stat icon="store" label={t('home.stat.visibleListings')} value={listings.data?.count} loading={listings.isLoading} />
          </div>
          <section className="space-y-3">
            <h2 className="text-xl text-soil">{t('home.consentOverview')}</h2>
            <p className="muted">{t('home.consentNote')}</p>
            {members.isError && <ErrorState error={members.error} onRetry={() => void members.refetch()} />}
            {members.isSuccess && members.data.results.length === 0 && <EmptyState title={t('fpo.noMembers')} />}
            <ul className="grid gap-2 sm:grid-cols-2">
              {(members.data?.results ?? []).slice(0, 6).map((m) => {
                const s = consentState(m)
                return (
                  <Card as="li" key={m.id} className="flex items-center justify-between gap-2 !p-3">
                    <span className="font-semibold">{m.farmer_name}</span>
                    <StatusPill tone={s === 'granted' ? 'ok' : s === 'pending' ? 'warn' : 'err'}>{t(`memberships.${s}`)}</StatusPill>
                  </Card>
                )
              })}
            </ul>
          </section>
          <ActiveOrders orders={orders} />
        </>
      )}

      {role === 'platform_admin' && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat icon="sprout" label={t('home.stat.farms')} value={farms.data?.count} loading={farms.isLoading} />
          <Stat icon="store" label={t('home.stat.listings')} value={listings.data?.count} loading={listings.isLoading} />
          <Stat icon="receipt" label={t('home.stat.orders')} value={orders.data?.count} loading={orders.isLoading} />
        </div>
      )}
    </div>
  )
}
