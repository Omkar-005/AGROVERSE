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
/** For a farmer, Home also holds "my farms" and the profile: they are reached from Home and the header. */
const HOME_FARMER: NavItem = {
  ...HOME, match: ['/home', '/farms', '/profile', '/memberships', '/documents'],
}
const MARKET: NavItem = {
  key: 'market', to: '/listings', labelKey: 'nav.market', icon: 'store',
  match: ['/listings', '/offers', '/requirements', '/lots', '/orders'],
}
/** Everything about getting the crop off the field: machinery, labour crews, storage, crop plans. */
const WORK: NavItem = {
  key: 'work', to: '/equipment', labelKey: 'nav.work', icon: 'truck', match: ['/equipment', '/plans'],
}
const RESIDUE: NavItem = {
  key: 'residue', to: '/residue', labelKey: 'nav.residue', icon: 'layers', match: ['/residue'],
}
const SCHEMES: NavItem = {
  key: 'schemes', to: '/schemes', labelKey: 'nav.schemes', icon: 'receipt', match: ['/schemes'],
}
const FARMS: NavItem = { key: 'farms', to: '/farms', labelKey: 'nav.farms', icon: 'sprout', match: ['/farms'] }
const ADMIN_PINS: NavItem = {
  key: 'adminPins', to: '/admin/pin-reset', labelKey: 'nav.adminPins', icon: 'key', match: ['/admin'],
}
const FPO: NavItem = { key: 'fpo', to: '/fpo', labelKey: 'nav.fpo', icon: 'users', match: ['/fpo'] }

/**
 * The shell is resolved from the role; at most five bottom tabs. Only screens that have a working
 * backend are listed. The farmer now has all five: Schemes joined in Phase 6. At 360px five tabs
 * leave about 69px each, so a tab label must still fit on one line in Marathi - check that before
 * adding a sixth, and there is no room for one.
 * Industrial buyers, labour providers' sibling roles and scheme admins have no module screens yet:
 * the market API is agri-buyer only (BUYER = agri_buyer), so showing them a market would 403.
 */
const NAV: Record<RoleCode, NavItem[]> = {
  farmer: [HOME_FARMER, MARKET, WORK, RESIDUE, SCHEMES],
  fpo: [HOME, MARKET, WORK, FARMS, FPO],
  agri_buyer: [HOME, MARKET],
  industrial_buyer: [],
  machinery_provider: [WORK],
  labour_provider: [WORK],
  scheme_admin: [],
  platform_admin: [HOME, MARKET, FARMS, ADMIN_PINS],
}

/** Sections inside the Market tab, by what each role's API allows. */
const ORDERS_TAB = { to: '/orders', labelKey: 'market.tabs.orders' }
const MARKET_TABS: Record<RoleCode, { to: string; labelKey: string }[]> = {
  farmer: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/offers', labelKey: 'market.tabs.offers' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
    ORDERS_TAB,
  ],
  fpo: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
    ORDERS_TAB,
  ],
  agri_buyer: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/offers', labelKey: 'market.tabs.offers' },
    { to: '/requirements', labelKey: 'market.tabs.requirements' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
    ORDERS_TAB,
  ],
  platform_admin: [
    { to: '/listings', labelKey: 'market.tabs.listings' },
    { to: '/offers', labelKey: 'market.tabs.offers' },
    { to: '/requirements', labelKey: 'market.tabs.requirements' },
    { to: '/lots', labelKey: 'market.tabs.lots' },
    ORDERS_TAB,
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
  // The bell is in the shell, and the shell exists for every role that has tabs.
  if (under(path, '/notifications')) return NAV[role].length > 0
  return NAV[role].some((n) => n.match.some((m) => under(path, m)))
}

export function isActive(item: NavItem, path: string): boolean {
  return item.match.some((m) => under(path, m))
}
