import type { RoleCode } from './types'

export interface NavItem {
  to: string
  labelKey: string
  module?: 'kisanmandi' | 'khetisadhan' | 'fasalmitra' | 'avsheshsetu' | 'yojanamitra'
}

/**
 * The shell is resolved from the role. Only screens that have a working backend are listed:
 * module screens are added to this table as their phases ship.
 */
const NAV: Record<RoleCode, NavItem[]> = {
  farmer: [
    { to: '/profile', labelKey: 'nav.profile' },
    { to: '/farms', labelKey: 'nav.farms' },
    { to: '/memberships', labelKey: 'nav.memberships' },
  ],
  fpo: [
    { to: '/fpo', labelKey: 'nav.fpo' },
    { to: '/farms', labelKey: 'nav.memberFarms' },
  ],
  agri_buyer: [],
  industrial_buyer: [],
  machinery_provider: [],
  labour_provider: [],
  scheme_admin: [],
  platform_admin: [{ to: '/farms', labelKey: 'nav.allFarms' }],
}

export function navFor(role: RoleCode): NavItem[] {
  return NAV[role]
}

export function homeFor(role: RoleCode): string {
  return NAV[role][0]?.to ?? '/welcome'
}

export function canAccess(role: RoleCode, path: string): boolean {
  return NAV[role].some((n) => path === n.to || path.startsWith(n.to + '/'))
}
