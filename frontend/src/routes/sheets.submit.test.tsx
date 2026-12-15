// @vitest-environment jsdom
/**
 * No sheet may post a half-filled body when it is submitted untouched.
 *
 * `routes.i18n.test.tsx` opens every sheet and checks its strings; it never presses the sheet's
 * own submit. This file does: it opens each sheet, submits it WITHOUT TOUCHING A FIELD, and
 * judges what the app actually did against a declared outcome. Every sheet is one of three:
 *
 *   'blocked'   the form refused and no mutating request left the app. The right answer for any
 *               sheet with a required field, and the case most worth guarding: a farmer on a bad
 *               connection tapping twice must not create a booking for nothing.
 *   'confirms'  the sheet has nothing to fill in (a delete, a buy), so submitting it IS the
 *               action. The request must carry a path; an empty body is fine.
 *   'prefilled' the sheet opens holding valid values (the amount still owed, the quantity being
 *               countered, the only booking there is), so one tap is a deliberate action rather
 *               than an accident. The request must carry real values; a body of empty strings
 *               fails, because that means nothing was prefilled after all.
 *
 * PRESENCE BEFORE ABSENCE. "No request fired" is also what a sheet that never opened looks like,
 * and what a route that failed to render looks like. So nothing is judged until this file has
 * asserted the route rendered buttons, the sheet opened with a title that is declared below, it
 * shows real text, and a submit control was found. The coverage test at the end then requires
 * that every declared sheet was reached, bar the single one listed as undrivable with a reason.
 *
 * Adding a sheet? Add it to EXPECTED. A sheet that opens but is not declared fails on purpose:
 * what its empty submit does is a decision to make, not one to inherit.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, waitFor } from '@testing-library/react'
import { RouterProvider, createMemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../components/ui/Toast'
import { AuthProvider } from '../lib/auth'
import i18n from '../lib/i18n'
import { canAccess } from '../lib/roles'
import { fixtureFor } from './routes.fixtures'
import { routes } from '.'

const api = vi.hoisted(() => vi.fn())
vi.mock('../components/MapView', () => ({
  MapView: ({ onPick }: { onPick?: (lat: number, lng: number) => void }) => (
    <div data-testid="map-stub">
      {onPick && (
        <button type="button" onClick={() => onPick(19.99, 73.79)}>
          MAPSTUB
        </button>
      )}
    </div>
  ),
}))
vi.mock('../lib/api', async (orig) => ({ ...(await orig<typeof import('../lib/api')>()), api }))

/** Every sheet, by the i18n key of its title, and what an untouched submit must do. */
const EXPECTED: Record<string, 'blocked' | 'confirms' | 'prefilled'> = {
  'equipment.requestBooking': 'blocked',
  'equipment.addResource': 'blocked',
  'equipment.availability': 'blocked',
  'farms.add': 'blocked',
  'farms.edit': 'blocked',
  'farms.deleteTitle': 'confirms',
  'listings.add': 'blocked',
  // Its only controls open the camera or the file chooser; nothing is sent until a file is picked.
  'photos.title': 'blocked',
  // Opens holding a quantity of 1, so a buyer can order one unit in a single tap.
  'listings.placeOrder': 'prefilled',
  'offers.make': 'blocked',
  // Opens holding the offer's own quantity and price, so one tap counters at the same terms.
  'offers.counter': 'prefilled',
  'requirements.add': 'blocked',
  'lots.create': 'blocked',
  'lots.addListing': 'blocked',
  'lots.buy': 'confirms',
  'plans.new': 'blocked',
  'plans.changeDate': 'blocked',
  // Preselects the first booking in the list, so there is always a valid choice.
  'plans.attach': 'prefilled',
  'plans.attendance': 'blocked',
  'plans.harvestDone': 'blocked',
  'residue.declare': 'blocked',
  // Opens holding the amount still owed: one tap records payment in full, the common case in the
  // field. The overpayment CHECK constraint in PostgreSQL is what makes that safe to offer.
  'payments.record': 'prefilled',
  'schemes.questionsTitle': 'blocked',
}

/**
 * The one sheet this harness cannot drive, with its reason.
 *
 * equipment.availability paints later than every other sheet - long enough that catching it would
 * mean making every button on every route wait that long, which pushed this file past a minute
 * and started timing other routes out. `routes.i18n.test.tsx` does open it and check its strings,
 * so the sheet works; what is unverified is what its UNTOUCHED SUBMIT does. Recorded here so the
 * gap is visible, and asserted below so it cannot quietly grow.
 */
const NOT_REACHABLE_HERE: Record<string, string> = {
  'equipment.availability':
    'paints later than every other sheet; catching it here would make every button on every route wait as long, which times other routes out. Strings are covered by routes.i18n.test.tsx; the submit path is not.',
}

const ROUTES_WITH_SHEETS = [
  '/farms', '/listings', '/offers', '/requirements', '/lots', '/equipment',
  '/equipment/mine', '/equipment/bookings', '/plans', '/plans/p1', '/residue/r1',
  '/schemes/pm_kisan',
]  // fmt: skip

const ROLES = ['farmer', 'fpo', 'agri_buyer', 'machinery_provider', 'labour_provider'] as const
/** Every role that can reach the route: a sheet often belongs to only one of them. */
const rolesFor = (route: string) => ROLES.filter((r) => canAccess(r, route))

const MUTATING = new Set(['POST', 'PATCH', 'PUT', 'DELETE'])
const reached = new Set<string>()
let calls: { path: string; method: string; body: unknown }[] = []
let currentRole = 'farmer'

async function harness(path: string) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const view = render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>,
  )
  // A route that has rendered <main> may still be fetching its list, and a page with no buttons
  // yet makes every check below vacuous. Settle first, as routes.i18n.test.tsx does.
  await waitFor(
    () => {
      expect(qc.isFetching()).toBe(0)
      expect(view.container.querySelector('main')).not.toBeNull()
      expect(view.container.querySelector('[aria-busy="true"],.skeleton')).toBeNull()
    },
    { timeout: 4000 },
  ).catch(() => undefined)
  await act(async () => {
    await new Promise((r) => setTimeout(r, 30))
  })
  return { view, qc }
}

const click = async (el: HTMLElement) => {
  await act(async () => {
    el.click()
    await Promise.resolve()
  })
}

/** The control that submits: not cancel, close, skip or the sheet's own dismiss. */
function submitControl(dialog: HTMLElement): HTMLElement | undefined {
  const deny = /cancel|close|skip|नको|आत्ता|रद्द|बंद|छोड़/i
  return [...dialog.querySelectorAll<HTMLElement>('button, [type=submit]')]
    .filter((b) => !deny.test(b.textContent ?? ''))
    .pop()
}

beforeEach(async () => {
  calls = []
  api.mockReset()
  api.mockImplementation((path: string, opts?: { method?: string; body?: unknown }) => {
    const method = (opts?.method ?? 'GET').toUpperCase()
    if (MUTATING.has(method)) calls.push({ path, method, body: opts?.body })
    return fixtureFor(path, currentRole, 'en')
  })
  localStorage.setItem('agroverse.tokens', JSON.stringify({ access: 'a', refresh: 'r' }))
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('an untouched sheet never posts a half-filled body', () => {
  for (const route of ROUTES_WITH_SHEETS) {
    it(`${route}`, { timeout: 60_000 }, async () => {
      const roles = rolesFor(route)
      expect(roles.length, `${route}: no role can reach this route`).toBeGreaterThan(0)
      let buttonsSeen = 0

      for (const role of roles) {
        currentRole = role
        const { view: first } = await harness(route)
        const labels = [
          ...new Set(
            [...first.container.querySelectorAll<HTMLElement>('main button')]
              .map((b) => (b.textContent ?? '').trim())
              .filter(Boolean),
          ),
        ]
        cleanup()
        buttonsSeen += labels.length

        for (const label of labels) {
          const { view, qc } = await harness(route)
          const button = [...view.container.querySelectorAll<HTMLElement>('main button')].find(
            (b) => (b.textContent ?? '').trim() === label,
          )
          if (!button) {
            cleanup()
            continue
          }
          await click(button)

          // Map-gated forms need a pin before their sheet appears.
          const pin = view.container.querySelector<HTMLElement>('[data-testid=map-stub] button')
          if (pin) {
            await click(pin)
            const next = [...view.container.querySelectorAll<HTMLElement>('button')].find((b) =>
              /next|पुढे|आगे/i.test(b.textContent ?? ''),
            )
            if (next) await click(next)
          }

          // A sheet may fetch before it paints; wait rather than decide on one tick.
          // Some sheets fetch a list before they paint (the availability sheet is one), so wait
          // for the app to go quiet rather than for a fixed delay. A button that opens no sheet
          // starts no fetch, so it costs almost nothing and the run stays quick.
          await waitFor(() => expect(qc.isFetching()).toBe(0), { timeout: 3000 }).catch(
            () => undefined,
          )
          // Most buttons on a page open no sheet and pay this wait in full, so it is kept short.
          // One sheet needs longer than this and is recorded in NOT_REACHABLE_HERE rather than
          // slowing every button down to catch it.
          await waitFor(() => expect(document.body.querySelector('[role=dialog]')).not.toBeNull(), {
            timeout: 600,
            interval: 20,
          }).catch(() => undefined)
          const dialog = document.body.querySelector<HTMLElement>('[role=dialog]')
          if (!dialog) {
            cleanup()
            continue
          }

          // Presence before absence: a real sheet, with a declared title and real content.
          const title = (dialog.getAttribute('aria-label') ?? '').trim()
          expect(title, `${route} > "${label}": a dialog with no title`).toBeTruthy()
          const key = Object.keys(EXPECTED).find((k) => i18n.t(k) === title)
          expect(
            key,
            `${route} > "${label}": opened "${title}", which is not declared in EXPECTED`,
          ).toBeTruthy()
          expect(
            (dialog.textContent ?? '').replace(/\s/g, '').length,
            `${key}: the sheet rendered almost nothing`,
          ).toBeGreaterThan(20)

          const submit = submitControl(dialog)
          expect(submit, `${key}: no submit control found`).toBeTruthy()

          calls = []
          await click(submit!)
          reached.add(key!)

          if (EXPECTED[key!] === 'blocked') {
            expect(
              calls,
              `${key}: submitted untouched and sent ${JSON.stringify(calls)} - either a required ` +
                `field is missing from the form or it has no validation`,
            ).toHaveLength(0)
          } else {
            expect(calls.length, `${key}: nothing was sent`).toBeGreaterThan(0)
            expect(calls[0].path, `${key}: sent a request with no path`).toBeTruthy()
            if (EXPECTED[key!] === 'prefilled') {
              const body = (calls[0].body ?? {}) as Record<string, unknown>
              const filled = Object.entries(body).filter(([, v]) => v !== '' && v != null)
              expect(
                filled.length,
                `${key}: declared prefilled but sent ${JSON.stringify(body)}`,
              ).toBeGreaterThan(0)
            }
          }
          cleanup()
        }
      }
      // Per route: if no role found a single button, every check above was skipped.
      expect(buttonsSeen, `${route}: no buttons for any role - did it render?`).toBeGreaterThan(0)
    })
  }
})

describe('coverage', () => {
  it('every declared sheet was opened and submitted, or is listed as unreachable', () => {
    // Without this the file passes when a sheet stops opening: each per-route test would simply
    // find nothing to check and report success.
    expect(reached.size, 'no sheets were reached at all').toBeGreaterThan(0)
    const missed = Object.keys(EXPECTED).filter(
      (k) => !reached.has(k) && !(k in NOT_REACHABLE_HERE),
    )
    expect(missed, `declared sheets never reached: ${missed.join(', ')}`).toEqual([])
  })

  it('the unreachable list stays one entry long and every entry is justified', () => {
    // A recorded gap is fine; a growing one is how coverage quietly rots. If one of these starts
    // working, it must come off the list rather than sit here claiming to be impossible.
    for (const [key, reason] of Object.entries(NOT_REACHABLE_HERE)) {
      expect(reason.length, `${key}: needs a real reason`).toBeGreaterThan(40)
      expect(reached.has(key), `${key} is reachable now - take it off the list`).toBe(false)
    }
    expect(Object.keys(NOT_REACHABLE_HERE).length).toBeLessThanOrEqual(1)
  })
})
