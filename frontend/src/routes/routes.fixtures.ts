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


const PT = { type: 'Point', coordinates: [73.79, 19.99] }
const CROPS = [{ code: 'wheat', name: 'Wheat' }, { code: 'onion', name: 'Onion' }]
const UNITS = [
  { code: 'quintal', name: 'Quintal', dimension: 'mass' }, { code: 'acre', name: 'Acre', dimension: 'area' },
  { code: 'hectare', name: 'Hectare', dimension: 'area' }, { code: 'tonne', name: 'Tonne', dimension: 'mass' },
]
const listing = {
  id: 'l1', farmer_id: 'f1', farmer_name: 'Demo Farmer', crop: 'wheat', grade: 'A', quantity: '10.000', unit: 'quintal',
  committed_quantity: '0.000', available_quantity: '10.000', price_per_unit: '2400.00', available_from: '2026-12-20',
  location: PT, description: '', status: 'open', is_demo_data: true,
}
const farm = {
  id: 'fm1', farmer_id: 'f1', farmer_name: 'Demo Farmer', name: 'North plot', location: PT, boundary: null,
  area: '2.000', area_unit: 'acre', irrigation_source: 'well', is_demo_data: true,
}
const rev = (by: string, round: number) => ({ round, by, quantity: '5.000', price_per_unit: '2300.00', note: '', created_at: '2026-12-10T10:00:00Z' })
const offer = (side: string) => ({
  id: 'of1', listing: 'l1', crop: 'wheat', unit: 'quintal', buyer_name: 'Demo Buyer', status: 'open',
  revisions: [rev('buyer', 1)], whose_turn: side, my_side: side, is_demo_data: true,
})
const requirement = {
  id: 'rq1', crop: 'wheat', quantity: '20.000', unit: 'quintal', max_price_per_unit: '2500.00', min_grade: 'B',
  needed_by: '2027-01-10', location: PT, radius_km: 50, status: 'open', is_demo_data: true,
}
const lot = {
  id: 'lt1', fpo_name: 'Demo FPO', crop: 'wheat', unit: 'quintal', title: 'Wheat lot', price_per_unit: '2300.00',
  status: 'open', total_quantity: '10.000', is_demo_data: true,
  contributions: [{ id: 'c1', listing: 'l1', farmer_name: 'Demo Farmer', quantity: '10.000', lot_open: true }],
}
const sugg = [{ resource_id: 'res0', name: 'Demo tractor', category: 'tractor', distance_km: 4.2 }]
const plan = {
  id: 'p1', name: 'Wheat 2026', crop: 'wheat', farm: 'fm1', harvest_date: '2027-03-10', status: 'planned', source: 'farmer',
  suggested_machinery: sugg, commitments: [{ order_id: 'o1', quantity: '5.000', unit: 'quintal' }], flagged: [],
  bookings: [
    { booking_id: 'b1', resource_name: 'Demo crew', category: 'harvest_labour', kind: 'labour', status: 'confirmed',
      starts_at: '2027-03-10T09:00:00Z', ends_at: '2027-03-12T17:00:00Z', needs_reconfirmation: false,
      reconfirmation_reason: '', purpose: 'harvest', heads_booked: '10', person_days: 12 },
    { booking_id: 'b2', resource_name: 'Demo harvester', category: 'harvester', kind: 'machinery', status: 'requested',
      starts_at: '2027-03-10T09:00:00Z', ends_at: '2027-03-10T17:00:00Z', needs_reconfirmation: true,
      reconfirmation_reason: 'date_changed', purpose: 'harvest', heads_booked: null, person_days: null },
  ],
  is_demo_data: true,
}
const batch = {
  id: 'r1', crop: 'wheat', completed_on: '2027-03-12', status: 'declared', quantity: null, unit: null, farm_count: 1,
  suggested_vehicles: [{ resource_id: 'res9', name: 'Demo truck', category: 'transport_vehicle', distance_km: 6 }], is_demo_data: true,
}
const trace = {
  batch_id: 'r1',
  harvest_operation: { id: 'h1', plan_id: 'p1', plan_name: 'Wheat 2026', crop: 'wheat', completed_on: '2027-03-12' },
  farms: [{ farm_id: 'fm1', name: 'North plot', harvested_quantity: '12.000', unit: 'quintal' }],
}
const order = {
  id: 'o1', buyer_name: 'Demo Buyer', status: 'confirmed', total_amount: '100.00', payment_status: 'partial',
  amount_declared: '40.00', amount_remaining: '60.00', main_path: ['pending', 'confirmed', 'dispatched', 'delivered', 'completed'],
  transitions: [{ action: 'dispatch', to_status: 'dispatched', actor: 'seller' }, { action: 'cancel', to_status: 'cancelled', actor: 'buyer' }],
  lines: [{ id: 'ol1', listing: 'l1', crop: 'wheat', farmer_name: 'Demo Farmer', quantity: '5.000', unit: 'quintal', price_per_unit: '20.00', line_total: '100.00' }],
  events: [{ action: 'create', from_status: '', to_status: 'pending', actor_name: 'Demo Buyer', created_at: '2026-12-10T10:00:00Z' }],
  payments: [{ id: 'py1', amount: '40.00', method: 'cash', upi_reference: '', acknowledged_at: null, created_at: '2026-12-11T10:00:00Z' }],
  advance_percent: 0, advance_amount: '0.00', advance_received_at: null, seller_contact_phone: null,
  delivery: null, is_demo_data: true, created_at: '2026-12-10T10:00:00Z',
}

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

/** Schemes, built from the backend seed and question catalogue rather than from a hand-written
 *  list, so a scheme, benefit, document, unknown or question added in Python with no translation
 *  shows up here as a raw key instead of passing unnoticed. */
function seededSchemes(): { code: string; benefits: string[]; documents: string[]; unknowns: string[] }[] {
  const src = readFileSync(join(process.cwd(), '..', 'backend', 'yojanamitra', 'management', 'commands', 'seed_schemes.py'), 'utf8')
  const out: { code: string; benefits: string[]; documents: string[]; unknowns: string[] }[] = []
  const list = (body: string, field: string) => {
    const m = body.match(new RegExp(`"${field}":\\s*\\[([^\\]]*)\\]`))
    return m ? [...m[1].matchAll(/"([a-z0-9_]+)"/g)].map((x) => x[1]) : []
  }
  const parts = src.split(/\n    \{\n/).slice(1)
  for (const body of parts) {
    const code = body.match(/"code":\s*"([a-z0-9_]+)"/)?.[1]
    if (!code) continue
    out.push({ code, benefits: list(body, 'benefits'), documents: list(body, 'documents'), unknowns: list(body, 'unknowns') })
  }
  return out
}

function catalogueQuestions(): { code: string; answers: string[]; family: boolean }[] {
  const src = readFileSync(join(process.cwd(), '..', 'backend', 'yojanamitra', 'questions.py'), 'utf8')
  const out: { code: string; answers: string[]; family: boolean }[] = []
  for (const m of src.matchAll(/Question\(\s*\n\s*code="([a-z0-9_]+)",[\s\S]*?\n    \),/g)) {
    const body = m[0]
    const answers = /EMPLOYMENT_ANSWERS/.test(body) ? ['none', 'group_d_mts', 'other'] : ['yes', 'no']
    out.push({ code: m[1], answers, family: /family_scoped=True/.test(body) })
  }
  return out
}

/** Static rule messages, read from rules.py, so a new rule with no translation is caught too. */
function ruleMessageKeys(): string[] {
  const src = readFileSync(join(process.cwd(), '..', 'backend', 'yojanamitra', 'rules.py'), 'utf8')
  return [...new Set([...src.matchAll(/message_i18n_key="(schemes\.[a-z0-9_.]+)"/g)].map((m) => m[1]))]
}

const SCHEME_SEED = seededSchemes()
const SCHEME_QUESTIONS = catalogueQuestions()
/** A superset of every parameter any rule message interpolates; unused ones are ignored by i18next. */
const RULE_PARAMS = {
  farms: 2, area_ha: '1.800', threshold_ha: '5.0', owned_area_ha: '2.000', cap_percent: '2.0',
  season: 'kharif', question: 'family_income_tax',
}
const ruleResult = (key: string, outcome: string, extra: Record<string, unknown> = {}) => ({
  rule_code: 'declaration', outcome, message_i18n_key: key, params: RULE_PARAMS,
  source_clause: 'PM-KISAN Operational Guidelines 4.1(b)(v)', needs_question: 'family_income_tax',
  needs_profile_field: null, remediable: false, self_declared: outcome !== 'unknown',
  declared_at: outcome !== 'unknown' ? '2026-12-11T10:00:00Z' : null,
  gap: outcome === 'fail'
    ? { value: '2.400', limit: '2.0', unit_i18n_key: 'units.hectare', label_i18n_key: 'schemes.gapLabels.operational_area' }
    : null,
  ...extra,
})

/** Every rule message and every question verdict, so the detail page renders them all at least once. */
const ALL_RESULTS = [
  ...ruleMessageKeys().map((k) => ruleResult(k, k.endsWith('_pass') ? 'pass' : k.endsWith('_fail') ? 'fail' : 'unknown')),
  ...SCHEME_QUESTIONS.flatMap((q) => [
    ruleResult(`schemes.questions.${q.code}_pass`, 'pass'),
    ruleResult(`schemes.questions.${q.code}_fail`, 'fail'),
    ruleResult(`schemes.questions.${q.code}_unknown`, 'unknown', { remediable: true }),
  ]),
]

const schemeOf = (s: { code: string; benefits: string[]; documents: string[]; unknowns: string[] }) => ({
  id: `sch-${s.code}`, code: s.code, name: s.code.toUpperCase(), name_i18n_key: `schemes.names.${s.code}`,
  summary_i18n_key: `schemes.summaries.${s.code}`, authority: 'Demo authority',
  level: s.code.startsWith('mahadbt') ? 'state' : 'central', state: s.code.startsWith('mahadbt') ? 'Maharashtra' : '',
  status: 'active', source_citation: 'Demo citation of the published guideline', source_read_on: '2026-12-11',
  recheck_before: null, apply_route_i18n_key: `schemes.apply.${s.code}`, apply_url: 'https://example.gov.in/',
  benefit_value_rs: s.code === 'pm_kisan' ? '6000.00' : null,
  benefit_period_i18n_key: s.code === 'pm_kisan' ? 'schemes.periods.per_year' : '',
  deadline: null,
  benefit_i18n_keys: s.benefits.map((b) => `schemes.benefits.${s.code}.${b}`),
  document_i18n_keys: s.documents.map((d) => `schemes.documents.${d}`),
  unknown_i18n_keys: s.unknowns.map((u) => `schemes.unknowns.${s.code}.${u}`),
  is_demo_data: false,
})

const SUMMARIES = ['likely_eligible_self_declared', 'more_info_needed', 'action_needed', 'not_eligible']
const GROUP_OF: Record<string, string> = {
  likely_eligible_self_declared: 'potentially_eligible', more_info_needed: 'more_info_required',
  action_needed: 'more_info_required', not_eligible: 'not_eligible',
}
const GROUP_ORDER = ['potentially_eligible', 'more_info_required', 'not_eligible']
const evaluationOf = (s: ReturnType<typeof seededSchemes>[number], i: number) => ({
  scheme: schemeOf(s),
  summary: SUMMARIES[i % SUMMARIES.length],
  summary_i18n_key: `schemes.summary.${SUMMARIES[i % SUMMARIES.length]}`,
  group: GROUP_OF[SUMMARIES[i % SUMMARIES.length]],
  warning_i18n_keys: ['schemes.warning.self_declared_recovery', 'schemes.warning.incomplete_source'],
  needs_questions: SCHEME_QUESTIONS.map((q) => q.code),
  needs_profile_fields: ['operational_area'],
  results: ALL_RESULTS,
})

const SCHEME_EVALUATIONS = SCHEME_SEED.map(evaluationOf)
  .sort((a, b) => GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group))
const SCHEME_GROUPS = GROUP_ORDER.map((code) => ({
  code, i18n_key: `schemes.groups.${code}`,
  count: SCHEME_EVALUATIONS.filter((e) => e.group === code).length,
}))
const SCHEME_COVERAGE = {
  count: SCHEME_EVALUATIONS.length,
  central_count: SCHEME_EVALUATIONS.filter((e) => e.scheme.level === 'central').length,
  states: ['Maharashtra'], last_updated: '2026-12-11',
  directory_url: 'https://www.myscheme.gov.in/',
}
const QUESTION_PAYLOAD = SCHEME_QUESTIONS.map((q, i) => ({
  code: q.code, i18n_key: `schemes.questions.${q.code}`, help_i18n_key: `schemes.questions.${q.code}_help`,
  answers: q.answers, source_clause: 'PM-KISAN Operational Guidelines 4.1', family_scoped: q.family,
  tags: ['pm_kisan'], answer: i === 0 ? q.answers[0] : null,
  declared_at: i === 0 ? '2026-12-11T10:00:00Z' : null,
}))

export function fixtureFor(path: string, role: string, lang: string): Promise<unknown> {
  const p = path.split('?')[0]
  if (p === '/auth/me/') {
    return Promise.resolve({
      id: 'u1', username: 'test_user', name: 'Test User', role, role_name: role,
      preferred_language: lang, farmer_profile_id: null, fpo_ids: [], is_demo_data: true, must_change_pin: false,
    })
  }
  // ids ending in 404 (o404, p404, r404) exercise each detail page's not-found state
  if (/\/(o|p|r)404\//.test(p)) return Promise.reject(new ApiError(404, { detail: 'Not found.' }))
  const me = role
  if (p === '/farmers/me/') {
    return Promise.resolve({
      id: 'f1', name: 'Demo Farmer', phone: '+919000000001', contact_phone: '', village: 'Pimpalgaon',
      district: 'Nashik', land_area: '2.000', land_area_unit: 'acre',
      operational_area: '1.500', operational_area_unit: 'hectare', is_demo_data: true,
    })
  }
  if (p === '/notifications/unread-count/') return Promise.resolve({ unread_count: 2 })
  if (p === '/notifications/') {
    return Promise.resolve({
      ...page([
        { id: 'n1', kind: 'order.placed', params: { actor: 'Demo Buyer', crop: 'onion', quantity: '4', unit: 'quintal', amount: '7600.00' }, link_type: 'order', link_id: 'o1', read_at: null, created_at: '2026-12-20T10:00:00Z' },
        { id: 'n2', kind: 'schemes.newly_eligible', params: { count: 2, scheme_codes: ['pm_kisan', 'pmfby'] }, link_type: 'schemes', link_id: null, read_at: '2026-12-19T10:00:00Z', created_at: '2026-12-19T09:00:00Z' },
      ]),
      unread_count: 1,
    })
  }
  if (p === '/farms/') return Promise.resolve(page([farm]))
  if (p === '/documents/') {
    return Promise.resolve(page([{
      id: 'd1', doc_type: 'land_record', original_name: 'satbara-2026', content_type: 'application/pdf',
      size_bytes: 120000, created_at: '2026-12-01T10:00:00Z',
    }]))
  }
  if (p === '/market/crops/') return Promise.resolve(CROPS)
  if (p === '/units/') return Promise.resolve(UNITS)
  if (p === '/market/listings/') return Promise.resolve(page([listing]))
  if (p === '/market/offers/') return Promise.resolve(page([offer(me === 'farmer' || me === 'fpo' ? 'seller' : 'buyer')]))
  if (p === '/market/requirements/') return Promise.resolve(page([requirement]))
  if (/\/market\/requirements\/[^/]+\/matches\/$/.test(p)) return Promise.resolve([])
  if (p === '/market/lots/') return Promise.resolve(page([lot]))
  if (p === '/market/orders/') return Promise.resolve(page([order]))
  if (p === '/market/orders/o1/') return Promise.resolve(order)
  // named actions (dispatch, cancel, ...) answer with the updated order; an empty object crashed the page
  if (/^\/market\/orders\/[^/]+\/(dispatch|cancel|confirm|deliver|complete)\/$/.test(p)) return Promise.resolve(order)
  if (p === '/plans/') return Promise.resolve(page([plan]))
  if (p === '/plans/p1/') return Promise.resolve(plan)
  if (/\/plans\/p1\/attendance\/$/.test(p)) return Promise.resolve([])
  if (p === '/residue/batches/') return Promise.resolve(page([batch]))
  if (p === '/residue/batches/r1/') return Promise.resolve(batch)
  if (p === '/residue/batches/r1/trace/') return Promise.resolve(trace)
  if (p === '/equipment/resources/') return Promise.resolve(page(CATEGORIES.map(resource)))
  if (p === '/equipment/categories/') return Promise.resolve(CATEGORIES.map((c) => ({ ...c, name: c.code })))
  if (p === '/schemes/eligibility/') {
    return Promise.resolve({
      schemes: SCHEME_EVALUATIONS, groups: SCHEME_GROUPS, coverage: SCHEME_COVERAGE,
      newly_eligible: [{ id: 'n1', scheme_codes: [SCHEME_EVALUATIONS[0].scheme.code] }],
    })
  }
  if (p === '/schemes/questions/') return Promise.resolve({ questions: QUESTION_PAYLOAD })
  if (/^\/schemes\/[a-z0-9_]+\/eligibility\/$/.test(p)) {
    const code = p.split('/')[2]
    return Promise.resolve(SCHEME_EVALUATIONS.find((e) => e.scheme.code === code) ?? SCHEME_EVALUATIONS[0])
  }
  if (p === '/equipment/bookings/') {
    return Promise.resolve(page(['requested', 'confirmed', 'completed', 'rejected', 'cancelled'].map(booking)))
  }
  return Promise.resolve(EMPTY)
}
