// @vitest-environment jsdom
/**
 * No raw translation key may ever reach the screen. This renders every route, as every role that can
 * reach it, in each of the three languages, and checks PRESENCE before absence: no render error, no
 * console.error, <main> and a nav landmark, a heading (or the not-found alert), at least MIN_CHARS of
 * text. Only then does it scan visible text and the text-bearing attributes (placeholder, aria-label,
 * title, alt) for key-shaped strings, and again after expanding every collapsed disclosure, since a
 * collapsed section renders none of its strings. i18n is strict here (lib/i18n.ts): a missing key throws.
 *
 * CLICK-ONLY SHEETS. A sheet opens only after a click, so the route render alone never sees it. For
 * every distinct button label on a route this file mounts the route afresh, clicks the button, and
 * checks whatever sheet opens: it has a title, shows >= 20 characters, leaks no key. Forms that wait
 * for a map pin ("pick a point, then Next") are driven through a stubbed MapView (leaflet cannot run
 * in jsdom) by clicking the buttons that appear. The last test then requires that EVERY sheet below
 * was opened in EVERY language and that its title is exactly the translation of its key. The sheets,
 * and how each is reached:
 *   equipment.requestBooking  (Equipment: "Request booking")      equipment.addResource (My resources: "Add a resource")
 *   equipment.availability    (My resources: "Availability")      payments.record (Bookings: "Record a payment")
 *   farms.add                 (Farms: Add a farm > pin > Next)    farms.edit (Farms: Edit > Next)
 *   farms.deleteTitle         (Farms: Delete)                     listings.add (Listings: New listing > pin > Next)
 *   listings.placeOrder, offers.make  (Listings: order / offer)   offers.counter (Offers: counter)
 *   requirements.add          (Requirements: Post a need > pin > Next)
 *   lots.create, lots.addListing, lots.buy   (Lots)               plans.new (Plans: New crop plan)
 *   plans.changeDate, plans.attach, plans.attendance, plans.harvestDone   (Plan detail)
 *   residue.declare           (Residue detail: declare quantity)
 *   schemes.questionsTitle    (Scheme detail: answer the questions)
 * NOT covered by this file: what happens after a sheet is SUBMITTED (the three sheets with their own
 * component tests, BookingSheet / ResourceSheet / PaymentSheet, assert request bodies, in English).
 * Typing into a field and validation messages are likewise not exercised here.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, waitFor } from '@testing-library/react'
import { Component, type ReactNode } from 'react'
import { RouterProvider, createMemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../components/ui/Toast'
import en from '../locales/en.json'
import { AuthProvider } from '../lib/auth'
import i18n from '../lib/i18n'
import { canAccess } from '../lib/roles'
import { fixtureFor } from './routes.fixtures'
import { routes } from '.'

const api = vi.hoisted(() => vi.fn())
// Leaflet cannot run in jsdom. The stub offers one button that picks a point, so the forms that
// wait for a map pin ("pick a point, then Next") can reach their sheets.
vi.mock('../components/MapView', () => ({
  MapView: ({ onPick }: { onPick?: (lat: number, lng: number) => void }) => (
    <div data-testid="map-stub">{onPick && <button type="button" onClick={() => onPick(19.99, 73.79)}>MAPSTUB</button>}</div>
  ),
}))
vi.mock('../lib/api', async (orig) => ({ ...(await orig<typeof import('../lib/api')>()), api }))

const LANGS = ['mr', 'hi', 'en'] as const
const ROLES = ['farmer', 'fpo', 'agri_buyer', 'machinery_provider', 'labour_provider', 'platform_admin'] as const
const ROUTES = [
  '/home', '/offers', '/requirements', '/lots', '/profile', '/farms', '/memberships', '/fpo',
  '/listings', '/equipment', '/equipment/bookings', '/equipment/mine', '/plans', '/plans/p1', '/plans/p404',
  '/residue', '/residue/r1', '/residue/r404', '/orders', '/orders/o1', '/orders/o404', '/welcome',
  '/schemes', '/schemes/pm_kisan', '/documents', '/notifications',
]
/** Smallest real route (a 404 detail's error state) renders ~34 characters; an empty tree renders 0. */
const MIN_CHARS = 20
const NAMESPACES = new Set(Object.keys(en))
const DOTTED = /^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$/

/** Strings on screen that look like a translation key. Pure, so it can be tested on its own. */
export function leakedKeys(root: ParentNode, exists: (k: string) => boolean): string[] {
  const out = new Set<string>()
  const test = (raw: string | null | undefined) => {
    const s = (raw ?? '').trim()
    if (!s || /\s/.test(s) || !DOTTED.test(s)) return
    if (NAMESPACES.has(s.split('.')[0]) || !exists(s)) out.add(s)
  }
  const walker = document.createTreeWalker(root as Node, NodeFilter.SHOW_TEXT)
  for (let n = walker.nextNode(); n; n = walker.nextNode()) test(n.nodeValue)
  root.querySelectorAll('[placeholder],[aria-label],[title],[alt],button[value],option').forEach((el) => {
    for (const a of ['placeholder', 'aria-label', 'title', 'alt']) test(el.getAttribute(a))
    if (el.tagName === 'BUTTON') test(el.getAttribute('value'))
  })
  return [...out]
}

class Catch extends Component<{ children: ReactNode; onError: (e: Error) => void }, { bad: boolean }> {
  state = { bad: false }
  static getDerivedStateFromError() { return { bad: true } }
  componentDidCatch(e: Error) { this.props.onError(e) }
  render() { return this.state.bad ? null : this.props.children }
}

async function show(path: string, role: string, lang: string) {
  const errors: Error[] = []
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  api.mockImplementation((p: string) => fixtureFor(p, role, lang))
  localStorage.setItem('agroverse.tokens', JSON.stringify({ access: 'a', refresh: 'r' }))
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const view = render(
    <QueryClientProvider client={qc}>
      <ToastProvider><AuthProvider><Catch onError={(e) => errors.push(e)}><RouterProvider router={router} /></Catch></AuthProvider></ToastProvider>
    </QueryClientProvider>,
  )
  await waitFor(() => {
    expect(qc.isFetching()).toBe(0)
    expect(view.container.querySelector('main')).not.toBeNull()
    expect(view.container.querySelector('[aria-busy="true"],.skeleton')).toBeNull()
  }, { timeout: 4000 }).catch(() => undefined)
  await act(async () => { await new Promise((r) => setTimeout(r, 30)) })
  return { view, errors }
}


/** Every sheet title key in the app (grep `<Sheet` ... title={t('...')}). Keep in step with the code:
 *  the last test fails if a sheet is neither reached by the click-through nor listed as unreached. */
export const SHEET_TITLES = [
  'equipment.requestBooking', 'equipment.addResource', 'equipment.availability', 'farms.add', 'farms.edit',
  'farms.deleteTitle', 'listings.add', 'lots.addListing', 'lots.create', 'lots.buy', 'offers.counter',
  'requirements.add', 'listings.placeOrder', 'offers.make', 'plans.changeDate', 'plans.attach',
  'plans.attendance', 'plans.harvestDone', 'plans.new', 'residue.declare', 'payments.record',
  'schemes.questionsTitle',
] as const
/** Sheets the click-through does not open (they need data or a state the fixtures do not provide). */
const UNREACHED: readonly string[] = []
const reached = new Map<string, Set<string>>() // language -> sheet titles that opened and were checked

/** Check one open sheet: it has a title, shows text, leaks no key. Returns problems. */
async function checkSheet(dlg: Element, lang: string, where: string) {
  const problems: string[] = []
  const title = dlg.getAttribute('aria-label') ?? ''
  const count = () => (dlg.textContent ?? '').replace(/\s/g, '').length
  // a sheet may be fetching its list when it opens: give it up to 500 ms before calling it empty
  for (let w = 0; w < 25 && count() < 20; w++) await act(async () => { await new Promise((r) => setTimeout(r, 20)) })
  if (!title) problems.push(`${where}: a sheet opened with no title`)
  if (count() < 20) problems.push(`${where}: sheet "${title}" rendered almost no text (${count()})`)
  for (const k of leakedKeys(dlg, (x) => i18n.exists(x))) problems.push(`${where}: sheet "${title}" shows raw key ${k}`)
  reached.get(lang)?.add(title)
  await act(async () => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await new Promise((r) => setTimeout(r, 15))
  })
  return problems
}

const clickables = () =>
  [...document.querySelectorAll<HTMLElement>('main button:not([role="radio"]):not([disabled])')]
const click = (b: HTMLElement) => act(async () => { b.click(); await new Promise((r) => setTimeout(r, 15)) })

/**
 * For each distinct button label in <main>: mount the route afresh, click that button, and if a sheet
 * opens check it. If no sheet opens but the page changed (a form step such as "pick a point, then
 * Next"), click the buttons that appeared as a second level. Fresh mounts matter: opening one form
 * replaces the page's buttons, so a single pass would never reach the rest.
 */
async function openEverySheet(path: string, role: string, lang: string) {
  const problems: string[] = []
  const labels = [...new Set(clickables().map((b) => (b.textContent ?? '').trim()))].filter(Boolean)
  for (const label of labels) {
    cleanup()
    await show(path, role, lang)
    const first = clickables().find((b) => (b.textContent ?? '').trim() === label)
    if (!first) continue
    await click(first)
    const dlg = document.querySelector('[role="dialog"]')
    if (dlg) { problems.push(...(await checkSheet(dlg, lang, `${role} ${path} [${label}]`))); continue }
    // second level: buttons enabled by an earlier click (pick a point -> "Next") appear one by one
    const done = new Set([label])
    for (let round = 0; round < 4; round++) {
      const next = clickables().find((b) => !done.has((b.textContent ?? '').trim()))
      if (!next) break
      const name = (next.textContent ?? '').trim()
      done.add(name)
      await click(next)
      const d2 = document.querySelector('[role="dialog"]')
      if (d2) { problems.push(...(await checkSheet(d2, lang, `${role} ${path} [${label} > ${name}]`))); break }
    }
  }
  return problems
}

describe('leakedKeys (the scanner itself)', () => {
  it('finds namespaced and unknown dotted tokens, in text and attributes, and nothing else', () => {
    document.body.innerHTML =
      '<p>resourceCategories.transport_vehicle</p><p>1.5 tonne</p><p>e.g. this</p><p>Nashik</p>' +
      '<input placeholder="payments.upiRef"><p>made.up_key</p><p>₹1,200.50</p>'
    expect(leakedKeys(document.body, () => false).sort()).toEqual(
      ['made.up_key', 'payments.upiRef', 'resourceCategories.transport_vehicle'].sort(),
    )
    document.body.innerHTML = '' // the bad HTML above must not leak into the route renders
  })
})

describe('no raw translation key reaches any route', () => {
  beforeEach(() => { api.mockReset(); localStorage.clear() })
  afterEach(cleanup)

  const cases = ROLES.flatMap((role) => ROUTES.filter((p) => canAccess(role, p)).map((p) => [role, p] as const))
  for (const lang of LANGS) {
    it.each(cases)(`${lang}: %s on %s`, async (role, path) => {
      await i18n.changeLanguage(lang)
      if (!reached.has(lang)) reached.set(lang, new Set())
      const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined)
      let consoleErrors: string[]
      try {
        var { view, errors } = await show(path, role, lang) // eslint-disable-line no-var
      } finally {
        consoleErrors = spy.mock.calls.map((c) => String(c[0]).slice(0, 200))
        spy.mockRestore()
      }
      // PRESENCE first: a route that rendered nothing must fail, not pass the absence check below.
      expect(errors.map((e) => e.message), 'a route threw while rendering').toEqual([])
      expect(consoleErrors, 'console.error during render').toEqual([])
      const main = view.container.querySelector('main')
      expect(main, 'the route did not render <main>').not.toBeNull()
      expect(view.container.querySelector('nav'), 'no navigation landmark').not.toBeNull()
      const chars = (main!.textContent ?? '').replace(/\s/g, '').length
      expect(chars, 'route rendered (almost) no text').toBeGreaterThanOrEqual(MIN_CHARS)
      expect(
        main!.querySelector('h1,h2,[role="alert"]'),
        'no heading (or error alert for a 404 detail) in the route',
      ).not.toBeNull()
      expect(main!.textContent, "React Router's default error page rendered").not.toMatch(/Unexpected Application Error/)
      // ...then ABSENCE.
      expect(leakedKeys(document.body, (k) => i18n.exists(k)).join(' | '), 'raw keys on screen').toBe('')
      // ...including anything hidden behind a disclosure. A collapsed section renders nothing,
      // so its strings would never be scanned: expand every aria-expanded=false control and scan
      // again. (The not-eligible scheme group is collapsed by default.)
      const expanders = [...main!.querySelectorAll<HTMLElement>('[aria-expanded="false"]')]
      for (const btn of expanders) await click(btn)
      if (expanders.length) {
        const after = (main!.textContent ?? '').replace(/\s/g, '').length
        expect(after, 'expanding a disclosure rendered nothing').toBeGreaterThan(chars)
        expect(
          leakedKeys(document.body, (k) => i18n.exists(k)).join(' | '),
          'raw keys inside an expanded disclosure',
        ).toBe('')
      }
      // ...and every sheet reachable by clicking, each in a fresh mount.
      expect((await openEverySheet(path, role, lang)).join(' ## '), 'sheet problems').toBe('')
    }, 20000)
  }
  it('covers a meaningful number of route x role pairs', () => {
    expect(cases.length).toBeGreaterThan(30)
  })

  it('records which sheets the click-through reached, in every language', () => {
    const report: Record<string, string[]> = {}
    for (const lang of LANGS) {
      const opened = reached.get(lang) ?? new Set<string>()
      expect(opened.size, `${lang}: no sheet was opened at all (the click-through did nothing)`).toBeGreaterThan(0)
      report[lang] = SHEET_TITLES.filter((k) => !opened.has(i18n.getFixedT(lang)(k)))
    }
    // The same sheets are unreached in every language; this is the explicit list (see header).
    console.log('SHEETS NOT REACHED BY CLICK-THROUGH:', JSON.stringify(report.en))
    expect(report.mr).toEqual(report.en)
    expect(report.hi).toEqual(report.en)
    expect(report.en).toEqual([...UNREACHED])
  })
})
