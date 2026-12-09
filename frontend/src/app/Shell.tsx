import { NavLink, Outlet } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { DemoBadge } from '../components/DemoBadge'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { useAuth } from '../lib/auth'
import { navFor } from '../lib/roles'

/** Role-resolved shell: the navigation is computed from the signed-in user's role. */
export function Shell() {
  const { t } = useTranslation()
  const { user, signOut } = useAuth()
  if (!user) return null
  const nav = navFor(user.role)
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 p-3">
          <span className="text-xl font-bold text-kisanmandi">{t('app.name')}</span>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm">
              {user.name || user.phone} · <span className="text-muted">{t(`roles.${user.role}`)}</span>
              <DemoBadge show={user.is_demo_data} />
            </span>
            <LanguageSwitcher />
            <button className="btn btn-outline" onClick={signOut}>
              {t('common.signOut')}
            </button>
          </div>
        </div>
        {nav.length > 0 && (
          <nav className="mx-auto flex max-w-5xl gap-1 overflow-x-auto px-3">
            {nav.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                className={({ isActive }) =>
                  `inline-flex min-h-touch items-center border-b-2 px-3 text-base ${
                    isActive ? 'border-kisanmandi font-semibold text-kisanmandi' : 'border-transparent text-muted'
                  }`
                }
              >
                {t(n.labelKey)}
              </NavLink>
            ))}
          </nav>
        )}
      </header>
      {user.is_demo_data && (
        <p className="bg-amber-50 p-2 text-center text-sm text-amber-900">{t('demo.notice')}</p>
      )}
      <main className="mx-auto max-w-5xl p-3 sm:p-6">
        <Outlet />
      </main>
    </div>
  )
}
