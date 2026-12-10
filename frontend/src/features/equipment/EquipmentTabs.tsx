import { useTranslation } from 'react-i18next'
import { NavLink } from 'react-router-dom'
import { useAuth } from '../../lib/auth'

/** Sections of the Equipment tab. Providers also manage their own resources. */
export function EquipmentTabs() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const tabs = [
    { to: '/equipment', label: 'equipment.tabs.find', end: true },
    { to: '/equipment/bookings', label: 'equipment.tabs.bookings', end: false },
    ...(user?.role === 'farmer' ? [{ to: '/plans', label: 'equipment.tabs.plans', end: false }] : []),
    ...(user?.role === 'machinery_provider' || user?.role === 'labour_provider' ? [{ to: '/equipment/mine', label: 'equipment.tabs.mine', end: false }] : []),
  ]
  return (
    <nav aria-label={t('nav.equipment')} className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
      {tabs.map((tab) => (
        <NavLink
          key={tab.to} to={tab.to} end={tab.end}
          className={({ isActive }) =>
            `inline-flex shrink-0 items-center rounded-full border-2 px-4 font-semibold ${
              isActive ? 'border-khetisadhan bg-khetisadhan text-white' : 'border-line bg-paper text-ink'
            }`}
        >
          {t(tab.label)}
        </NavLink>
      ))}
    </nav>
  )
}
