// @vitest-environment jsdom
/**
 * No raw translation key may ever reach the screen. This renders every route, as every role that can
 * reach it, in each of the three languages, and scans all visible text and the text-bearing
 * attributes (placeholder, aria-label, title, alt, value of buttons) for something that looks like a
 * key. i18n runs in strict mode here (lib/i18n.ts): a missing key throws during render, so a leak
 * that the scan could not see (a key built from data) still fails the route.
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
vi.mock('../lib/api', async (orig) => ({ ...(await orig<typeof import('../lib/api')>()), api }))

const LANGS = ['mr', 'hi', 'en'] as const
const ROLES = ['farmer', 'fpo', 'agri_buyer', 'machinery_provider', 'labour_provider', 'platform_admin'] as const
const ROUTES = [
  '/home', '/offers', '/requirements', '/lots', '/profile', '/farms', '/memberships', '/fpo',
  '/listings', '/equipment', '/equipment/bookings', '/equipment/mine', '/plans', '/plans/p1',
  '/residue', '/residue/r1', '/orders', '/orders/o1', '/welcome',
]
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
      const { view, errors } = await show(path, role, lang)
      expect(errors.map((e) => e.message), 'a route threw while rendering').toEqual([])
      expect(view.container.querySelector('main'), 'the route did not render').not.toBeNull()
      expect(leakedKeys(document.body, (k) => i18n.exists(k)).join(' | '), 'raw keys on screen').toBe('')
    }, 20000)
  }
  it('covers a meaningful number of route x role pairs', () => {
    expect(cases.length).toBeGreaterThan(30)
  })
})
