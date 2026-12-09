import { describe, expect, it } from 'vitest'
import { canAccess, homeFor, navFor } from './roles'

describe('role-resolved navigation', () => {
  it('farmer lands on profile and can reach farms but not the FPO page', () => {
    expect(homeFor('farmer')).toBe('/profile')
    expect(canAccess('farmer', '/farms')).toBe(true)
    expect(canAccess('farmer', '/fpo')).toBe(false)
  })
  it('fpo reaches fpo and member farms but not memberships', () => {
    expect(homeFor('fpo')).toBe('/fpo')
    expect(canAccess('fpo', '/farms')).toBe(true)
    expect(canAccess('fpo', '/memberships')).toBe(false)
  })
  it('roles with no shipped screens go to the welcome page and see no nav', () => {
    for (const r of ['agri_buyer', 'industrial_buyer', 'machinery_provider', 'labour_provider', 'scheme_admin'] as const) {
      expect(navFor(r)).toEqual([])
      expect(homeFor(r)).toBe('/welcome')
      expect(canAccess(r, '/farms')).toBe(false)
    }
  })
})
