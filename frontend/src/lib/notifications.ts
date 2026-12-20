import { useQuery } from '@tanstack/react-query'
import type { TFunction } from 'i18next'
import { api } from './api'
import { money, qty } from './format'
import { cropName, unitName } from '../features/market/units'

export interface AppNotification {
  id: string
  kind: string
  params: Record<string, string | number | string[] | null>
  link_type: '' | 'order' | 'offer' | 'booking' | 'document' | 'membership' | 'schemes'
  link_id: string | null
  read_at: string | null
  created_at: string
}

export const POLL_MS = 30_000
export const UNREAD_KEY = ['notifications', 'unread-count'] as const

/**
 * The bell's number. One tiny request every 30 seconds. react-query skips the interval while the
 * tab is hidden (refetchIntervalInBackground is off) and refetches as soon as it is visible again,
 * so a phone in a pocket makes no requests.
 */
export function useUnreadCount(enabled = true) {
  return useQuery({
    queryKey: UNREAD_KEY,
    queryFn: () => api<{ unread_count: number }>('/notifications/unread-count/'),
    enabled,
    refetchInterval: POLL_MS,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    select: (d) => d.unread_count,
  })
}

/** Where tapping a notification goes. Kinds that belong to a different screen override the link type. */
export function routeFor(n: Pick<AppNotification, 'kind' | 'link_type' | 'link_id'>): string {
  if (n.kind === 'fpo.consent_granted' || n.kind === 'fpo.consent_revoked') return '/fpo'
  switch (n.link_type) {
    case 'order':
      return n.link_id ? `/orders/${n.link_id}` : '/orders'
    case 'offer':
      return '/offers'
    case 'booking':
      return '/equipment/bookings'
    case 'document':
      return '/documents'
    case 'membership':
      return '/memberships'
    case 'schemes':
      return '/schemes'
    default:
      return '/home'
  }
}

/** The sentence, in the reader's language, from the kind code and parameters. */
export function notificationText(t: TFunction, n: Pick<AppNotification, 'kind' | 'params'>): string {
  const p = n.params ?? {}
  const str = (v: unknown) => (v === null || v === undefined ? '' : String(v))
  const key = `notifications.kinds.${n.kind}`
  const count = Number(p.count ?? 0)
  return t(key, {
    defaultValue: t('notifications.kinds.unknown'),
    actor: str(p.actor),
    crop: p.crop ? cropName(t, str(p.crop)) : '',
    unit: p.unit ? unitName(t, str(p.unit)) : '',
    quantity: p.quantity ? qty(str(p.quantity)) : '',
    amount: p.amount ? money(str(p.amount)) : '',
    resource: str(p.resource),
    fpo: str(p.fpo),
    count,
  })
}
