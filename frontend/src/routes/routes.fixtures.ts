/** Canned API answers for the route-render guard: enough data that the real, data-driven code paths run. */
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { ApiError } from '../lib/api'

const EMPTY = { count: 0, next: null, previous: null, results: [] }
const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

/** Every category code the backend seeds, read from the seed migrations (not from the locale files,
 *  so a missing translation cannot hide by being absent from both sides). */
function seededCategories(): { code: string; kind: string }[] {
  const dir = join(process.cwd(), '..', 'backend', 'khetisadhan', 'migrations')
  const out = new Map<string, string>()
  for (const f of readdirSync(dir).filter((n) => /seed.*\.py$/.test(n))) {
    const src = readFileSync(join(dir, f), 'utf8')
    for (const m of src.matchAll(/\("([a-z_]+)", "[^"]+", "(machinery|storage|labour)"\)/g)) out.set(m[1], m[2])
    for (const m of src.matchAll(/code="([a-z_]+)",\s*defaults=\{"name": "[^"]+", "kind": "(machinery|storage|labour)"/g)) out.set(m[1], m[2])
  }
  return [...out].map(([code, kind]) => ({ code, kind }))
}
const CATEGORIES = seededCategories()

const resource = (c: { code: string; kind: string }, i: number) => ({
  id: `res${i}`, owner_id: 'o', owner_name: 'Demo Provider', category: c.code, category_kind: c.kind,
  name: `Demo ${c.code}`, description: '', location: { type: 'Point', coordinates: [73.79, 19.99] },
  district: 'Nashik', rate: '400.00', rate_unit: c.kind === 'labour' ? 'head_day' : c.kind === 'storage' ? 'day' : 'hour',
  capacity_quantity: c.kind === 'storage' ? '100' : c.kind === 'labour' ? '15' : null,
  capacity_unit: c.kind === 'storage' ? 'tonne' : c.kind === 'labour' ? 'head' : null,
  is_active: true, is_demo_data: true, distance_km: null,
})

const booking = (status: string, i: number) => ({
  id: `b${i}`, resource: 'res0', resource_name: 'Demo crew', category: 'harvest_labour', owner_name: 'Demo Provider',
  requester_name: 'Demo Farmer', starts_at: '2026-12-20T09:00:00Z', ends_at: '2026-12-22T17:00:00Z',
  quantity: '10', unit: 'head', status, note: '', total_price: '12000.00', decision_note: '',
  needs_reconfirmation: false, billed_units: 3, billing_unit: 'day', payment_status: 'partial',
  amount_declared: '4000.00', amount_remaining: '8000.00',
  payments: [{ id: 'pay1', amount: '4000.00', method: 'cash', upi_reference: '', acknowledged_at: null, created_at: '2026-12-21T10:00:00Z' }],
  transitions: status === 'requested' ? ['approve', 'reject', 'cancel'] : status === 'confirmed' ? ['complete', 'cancel'] : [],
  is_demo_data: true,
})

export function fixtureFor(path: string, role: string, lang: string): Promise<unknown> {
  const p = path.split('?')[0]
  if (p === '/auth/me/') {
    return Promise.resolve({
      id: 'u1', phone: '+919000000001', name: 'Test User', role, role_name: role,
      preferred_language: lang, farmer_profile_id: null, fpo_ids: [], is_demo_data: true,
    })
  }
  // detail routes use the ids o1 / p1 / r1: answer 404, so the page's error state is what renders
  if (/\/(o1|p1|r1)\//.test(p)) return Promise.reject(new ApiError(404, { detail: 'Not found.' }))
  if (p === '/equipment/resources/') return Promise.resolve(page(CATEGORIES.map(resource)))
  if (p === '/equipment/categories/') return Promise.resolve(CATEGORIES.map((c) => ({ ...c, name: c.code })))
  if (p === '/equipment/bookings/') {
    return Promise.resolve(page(['requested', 'confirmed', 'completed', 'rejected', 'cancelled'].map(booking)))
  }
  if (/\/(units|crops|categories)\/$/.test(p)) return Promise.resolve([])
  return Promise.resolve(EMPTY)
}
