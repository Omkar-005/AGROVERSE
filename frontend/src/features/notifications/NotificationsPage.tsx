import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { PageHeader } from '../../components/PageHeader'
import { Pager } from '../../components/Pager'
import { Button } from '../../components/ui/Button'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { api } from '../../lib/api'
import { relativeTime } from '../../lib/format'
import { type AppNotification, notificationText, routeFor, UNREAD_KEY } from '../../lib/notifications'
import type { Page } from '../../lib/types'

export function NotificationsPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const list = useQuery({
    queryKey: ['notifications', 'list', page],
    queryFn: () => api<Page<AppNotification>>(`/notifications/?page=${page}`),
    placeholderData: (prev) => prev,
  })
  const rows = list.data?.results ?? []
  const unread = list.data?.unread_count ?? 0

  const refreshCounts = () => {
    void qc.invalidateQueries({ queryKey: ['notifications'] })
  }
  const markRead = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/read/`, { method: 'POST' }),
    onSuccess: refreshCounts,
  })
  const markAll = useMutation({
    mutationFn: () => api<{ unread_count: number }>('/notifications/read-all/', { method: 'POST' }),
    onSuccess: (d) => {
      qc.setQueryData(UNREAD_KEY, { unread_count: d.unread_count })
      refreshCounts()
    },
  })

  const open = (n: AppNotification) => {
    if (!n.read_at) markRead.mutate(n.id)
    navigate(routeFor(n))
  }

  return (
    <div className="space-y-4 pb-24 md:pb-0">
      <PageHeader
        title={t('notifications.title')}
        thumbAction
        action={
          <Button variant="secondary" icon="check" disabled={unread === 0 || markAll.isPending} onClick={() => markAll.mutate()}>
            {t('notifications.markAll')}
          </Button>
        }
      />
      {list.isLoading && <SkeletonCards />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.isSuccess && rows.length === 0 && (
        <EmptyState title={t('notifications.empty')} hint={t('notifications.emptyHint')} />
      )}
      <ul className="space-y-2">
        {rows.map((n) => {
          const isNew = !n.read_at
          return (
            <li key={n.id}>
              <button
                type="button"
                onClick={() => open(n)}
                className={`flex min-h-[64px] w-full items-start gap-3 rounded-[var(--radius-card)] border p-3 text-left ${
                  isNew ? 'border-field bg-tint-ok' : 'border-line bg-paper'
                }`}
              >
                <span className="mt-2 flex h-3 w-3 shrink-0 items-center justify-center" aria-hidden={!isNew}>
                  {isNew && <span className="h-3 w-3 rounded-full bg-field" />}
                </span>
                <span className="min-w-0 flex-1">
                  {isNew && <span className="sr-only">{t('notifications.unread')}. </span>}
                  <span className={`block ${isNew ? 'font-semibold' : ''}`}>{notificationText(t, n)}</span>
                  <span className="muted block text-sm">{relativeTime(n.created_at, i18n.language)}</span>
                </span>
              </button>
            </li>
          )
        })}
      </ul>
      <Pager page={page} data={list.data} onChange={setPage} />
    </div>
  )
}
