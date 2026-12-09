import { NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../lib/auth'
import { marketTabsFor } from '../lib/roles'

/** Sections inside the Market tab. Only sections the role's API allows are shown. */
export function MarketTabs() {
  const { t } = useTranslation()
  const { user } = useAuth()
  if (!user) return null
  const tabs = marketTabsFor(user.role)
  if (tabs.length < 2) return null
  return (
    <nav aria-label={t('nav.market')} className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
      {tabs.map((tab) => (
        <NavLink
          key={tab.to} to={tab.to}
          className={({ isActive }) =>
            `inline-flex shrink-0 items-center rounded-full border-2 px-4 font-semibold ${
              isActive ? 'border-field bg-field text-white' : 'border-line bg-paper text-ink'
            }`}
        >
          {t(tab.labelKey)}
        </NavLink>
      ))}
    </nav>
  )
}
