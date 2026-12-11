import { describe, expect, it } from 'vitest'
import { canAccess, homeFor, isActive, marketTabsFor, navFor } from './roles'

describe('role-resolved navigation', () => {
  it('every role with screens lands on /home', () => {
    for (const r of ['farmer', 'fpo', 'agri_buyer', 'platform_admin'] as const) expect(homeFor(r)).toBe('/home')
  })
  it('a farmer has five tabs at most and orders live under Market', () => {
    // Five is the ceiling, and the farmer is now at it. At 360px five tabs leave about 69px each;
    // a sixth would push the Marathi labels onto two lines.
    expect(navFor('farmer').length).toBe(5)
    for (const r of ['farmer', 'fpo', 'agri_buyer', 'platform_admin'] as const)
      expect(navFor(r).length, r).toBeLessThanOrEqual(5)
    expect(navFor('farmer').map((n) => n.key)).toEqual(['home', 'market', 'work', 'residue', 'schemes'])
    expect(marketTabsFor('farmer').some((t) => t.to === '/orders')).toBe(true)
    expect(canAccess('farmer', '/residue/abc')).toBe(true)
    expect(canAccess('agri_buyer', '/residue')).toBe(false)
    expect(canAccess('farmer', '/schemes/pm_kisan')).toBe(true)
    expect(canAccess('agri_buyer', '/schemes')).toBe(false)
  })
  it('machinery providers land on equipment, and farmers can reach it too', () => {
    expect(homeFor('machinery_provider')).toBe('/equipment')
    expect(canAccess('machinery_provider', '/equipment/mine')).toBe(true)
    expect(canAccess('machinery_provider', '/farms')).toBe(false)
    expect(canAccess('farmer', '/equipment/bookings')).toBe(true)
    expect(canAccess('agri_buyer', '/equipment')).toBe(false)
  })
  it('farmer reaches farms, profile and memberships but not the FPO page', () => {
    expect(canAccess('farmer', '/farms')).toBe(true)
    expect(canAccess('farmer', '/memberships')).toBe(true)
    expect(canAccess('farmer', '/fpo')).toBe(false)
  })
  it('fpo reaches fpo, member farms and lots but not memberships', () => {
    expect(canAccess('fpo', '/fpo')).toBe(true)
    expect(canAccess('fpo', '/farms')).toBe(true)
    expect(canAccess('fpo', '/lots')).toBe(true)
    expect(canAccess('fpo', '/memberships')).toBe(false)
  })
  it('agri buyers reach market sections and orders (incl. detail) but not farms', () => {
    for (const p of ['/listings', '/offers', '/requirements', '/lots', '/orders', '/orders/abc']) {
      expect(canAccess('agri_buyer', p)).toBe(true)
    }
    expect(canAccess('agri_buyer', '/farms')).toBe(false)
  })
  it('market sections follow the API: only buyers post requirements, only fpo+buyers+farmers see lots', () => {
    const has = (r: Parameters<typeof marketTabsFor>[0], to: string) => marketTabsFor(r).some((t) => t.to === to)
    expect(has('agri_buyer', '/requirements')).toBe(true)
    expect(has('farmer', '/requirements')).toBe(false)
    expect(has('fpo', '/offers')).toBe(false)
  })
  it('the Market tab stays highlighted on its sub-sections', () => {
    const market = navFor('agri_buyer').find((n) => n.key === 'market')!
    expect(isActive(market, '/requirements')).toBe(true)
    expect(isActive(market, '/orders')).toBe(true) // Orders moved under Market (five-tab nav)
    expect(isActive(market, '/equipment')).toBe(false)
  })
  it('roles with no shipped screens go to the welcome page and see no nav', () => {
    for (const r of ['industrial_buyer', 'scheme_admin'] as const) {
      expect(navFor(r)).toEqual([])
      expect(homeFor(r)).toBe('/welcome')
      expect(canAccess(r, '/farms')).toBe(false)
    }
  })
})
