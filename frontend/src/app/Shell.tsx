import { Suspense } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../components/DemoBadge'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { Icon } from '../components/ui/Icon'
import { SkeletonCards } from '../components/ui/Skeleton'
import { useAuth } from '../lib/auth'
import { useUnreadCount } from '../lib/notifications'
import { canAccess, isActive, navFor } from '../lib/roles'

/** Role-resolved shell: bottom tabs on phones, left sidebar on desktop. */
export function Shell() {
  const { t } = useTranslation()
  const { user, signOut } = useAuth()
  const { pathname } = useLocation()
  const hasShell = !!user && navFor(user.role).length > 0
  const unread = useUnreadCount(hasShell).data ?? 0
  if (!user) return null
  const nav = navFor(user.role)
  const linkCls = (active: boolean) =>
    `flex items-center gap-3 rounded-[var(--radius-control)] px-4 font-semibold ${
      active ? 'bg-field text-white' : 'text-ink hover:bg-[#EFE9D8]'
    }`

  return (
    <div className="min-h-screen md:flex">
      <a href="#main" className="sr-only z-[2000] rounded-lg bg-paper px-4 py-3 font-semibold text-field focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:whitespace-nowrap focus:border-2 focus:border-field focus:shadow-lg">
        {t('nav.skip')}
      </a>
      {nav.length > 0 && (
        <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col gap-2 border-r border-line bg-paper p-4 md:flex">
          <div className="flex items-center gap-2 px-2 pb-4 pt-2 text-2xl font-bold text-field">
            <Icon name="leaf" size={28} className="text-leaf" />
            {t('app.name')}
          </div>
          <nav aria-label={t('nav.main')} className="flex flex-1 flex-col gap-1">
            {nav.map((n) => (
              <NavLink key={n.key} to={n.to} aria-current={isActive(n, pathname) ? 'page' : undefined} className={linkCls(isActive(n, pathname))}>
                <Icon name={n.icon} />
                {t(n.labelKey)}
              </NavLink>
            ))}
          </nav>
          <div className="space-y-2 border-t border-line pt-3">
            <p className="px-2 text-sm">
              <span className="font-semibold">{user.name || user.username}</span>
              <DemoBadge show={user.is_demo_data} />
              <br />
              <span className="muted">{t(`roles.${user.role}`)}</span>
            </p>
            <button type="button" className={`${linkCls(false)} w-full`} onClick={signOut}>
              <Icon name="logout" />
              {t('common.signOut')}
            </button>
          </div>
        </aside>
      )}

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-[500] flex items-center justify-between gap-1.5 border-b border-line bg-paper px-2 py-2 md:gap-2 md:px-6">
          <span className="hidden items-center gap-1.5 text-xl font-bold text-field min-[420px]:flex md:hidden">
            <Icon name="leaf" size={26} className="text-leaf" />
            <span className="sr-only">{t('app.name')}</span>
          </span>
          <span className="hidden text-sm muted md:block">{t('app.tagline')}</span>
          <div className="ml-auto flex items-center gap-1.5 md:gap-2">
            <LanguageSwitcher />
            {nav.length > 0 && (
              <NavLink
                to="/notifications"
                className="btn btn-outline relative !min-h-[44px] !min-w-[44px] !px-0"
                aria-label={unread > 0 ? t('notifications.bellUnread', { count: unread }) : t('notifications.bell')}
              >
                <Icon name="bell" />
                {unread > 0 && (
                  <span
                    data-testid="bell-badge"
                    className="absolute -right-1.5 -top-1.5 flex h-6 min-w-6 items-center justify-center rounded-full bg-chilli px-1 text-xs font-bold leading-none text-white"
                  >
                    {unread > 9 ? '9+' : unread}
                  </span>
                )}
              </NavLink>
            )}
            {canAccess(user.role, '/profile') && (
              <NavLink to="/profile" className="btn btn-outline !min-h-[44px] !min-w-[44px] !px-0 md:hidden" aria-label={t('nav.profile')}>
                <Icon name="user" />
              </NavLink>
            )}
            <button type="button" className="btn btn-outline !min-h-[44px] !min-w-[44px] !px-0 md:hidden" onClick={signOut} aria-label={t('common.signOut')}>
              <Icon name="logout" />
            </button>
          </div>
        </header>
        {user.is_demo_data && (
          <p className="bg-tint-warn px-3 py-2 text-center text-sm font-semibold text-soil">{t('demo.notice')}</p>
        )}
        <main id="main" tabIndex={-1} className="outline-none mx-auto max-w-5xl space-y-5 p-4 pb-28 md:p-8 md:pb-10">
          <Suspense fallback={<SkeletonCards />}>
            <Outlet />
          </Suspense>
        </main>
      </div>

      {nav.length > 0 && (
        <nav
          aria-label={t('nav.main')}
          className="fixed inset-x-0 bottom-0 z-[600] flex border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] shadow-[0_-4px_16px_rgb(90_62_43/0.1)] md:hidden"
        >
          {nav.map((n) => {
            const on = isActive(n, pathname)
            return (
              <NavLink
                key={n.key} to={n.to} aria-current={on ? 'page' : undefined}
                className={`flex min-h-[64px] min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-0.5 py-1.5 text-center text-[13px] font-semibold leading-tight ${on ? 'text-field' : 'text-muted'}`}
              >
                <span className={`flex h-8 w-14 items-center justify-center rounded-full ${on ? 'bg-tint-ok' : ''}`}>
                  <Icon name={n.icon} size={26} />
                </span>
                {t(n.labelKey)}
              </NavLink>
            )
          })}
        </nav>
      )}
    </div>
  )
}
