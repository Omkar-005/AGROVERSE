import type { IconName } from '../components/ui/Icon'
import type { RoleCode } from './types'

export interface NavItem {
  key: string
  to: string
  labelKey: string
  icon: IconName
  /** path prefixes that keep this tab highlighted and reachable */
  match: string[]
}

const HOME: NavItem = { key: 'home', to: '/home', labelKey: 'nav.home', icon: 'home', match: ['/home'] }
const MARKET: NavItem = {
  key: 'market', to: '/listings', labelKey: 'nav.market', icon: 'store',
  match: ['/listings', '/offers', '/requirements', '/lots'],
}
const EQUIPMENT: NavItem = {
  key: 'equipment', to: '/equipment', labelKey: 'nav.equipment', icon: 'sprout', match: ['/equipment', '/plans'],
}
const ORDERS: NavItem = { key: 'orders', to: '/orders', labelKey: 'nav.orders', icon: 'receipt', match: ['/orders'] }
const FARMS: NavItem = { key: 'farms', to: '/farms', labelKey: 'nav.farms', icon: 'sprout', match: ['/farms'] }
const PROFILE: NavItem = {
  key: 'profile', to: '/profile', labelKey: 'nav.profile', icon: 'user', match: ['/profile', '/memberships'],
}
const FPO: NavItem = { key: 'fpo', to: '/fpo', labelKey: 'nav.fpo', icon: 'users', match: ['/fpo'] }

/**
 * The shell is resolved from the role. Only screens that have a working backend are listed.
 * Industrial buyers, labour providers and scheme admins have no module screens yet:
 * the market API is agri-buyer only (BUYER = agri_buyer), so showing them a market would 403.
 */
const NAV: Record<RoleCode, NavItem[]> = {
  farmer: [HOME, MARKET, EQUIPMENT, ORDERS, FARMS, PROFILE],
  fpo: [HOME, MARKET, EQUIPMENT, ORDERS, FARMS, FPO],
  agri_buyer: [HOME, MARKET, ORDERS],
  industrial_buyer: [],
  machinery_provider: [EQUIPMENT],
  labour_provider: [EQUIPMENT],
  scheme_admin: [],
  platform_admin: [HOME, MARKET, ORDERS, FARMS],
}

/** Sections inside the Market tab, by what each role's API allows. */
const MARKET_TABS: Record<RoleCode, { to: string; labelKey: string }[]> = {
  farmer: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/offers', labelKey: 'market.tabs.offers' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
  ],
  fpo: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
  ],
  agri_buyer: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/offers', labelKey: 'market.tabs.offers' },
    { to: '/requirements', labelKey: 'market.tabs.requirements' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
  ],
  platform_admin: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/offers', labelKey: 'market.tabs.offers' },
    { to: '/requirements', labelKey: 'market.tabs.requirements' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
  ],
  industrial_buyer: [],
  machinery_provider: [],
  labour_provider: [],
  scheme_admin: [],
}

export function navFor(role: RoleCode): NavItem[] {
  return NAV[role]
}

export function marketTabsFor(role: RoleCode) {
  return MARKET_TABS[role]
}

export function homeFor(role: RoleCode): string {
  return NAV[role][0]?.to ?? '/welcome'
}

const under = (path: string, prefix: string) => path === prefix || path.startsWith(prefix + '/')

export function canAccess(role: RoleCode, path: string): boolean {
  return NAV[role].some((n) => n.match.some((m) => under(path, m)))
}

export function isActive(item: NavItem, path: string): boolean {
  return item.match.some((m) => under(path, m))
}
