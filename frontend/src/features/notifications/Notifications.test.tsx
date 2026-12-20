// @vitest-environment jsdom
/**
 * The bell and the notifications page.
 *
 * Presence before absence: every "no raw key" check first proves the sentence rendered, and every
 * "no request" check first proves requests were being made while visible.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Shell } from '../../app/Shell'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { notificationText, routeFor, type AppNotification } from '../../lib/notifications'
import { NotificationsPage } from './NotificationsPage'

const h = vi.hoisted(() => ({ api: vi.fn() }))
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api: h.api }))
vi.mock('../../lib/auth', () => ({
  useAuth: () => ({ user: { role: 'farmer', name: 'Demo Farmer', username: 'f', is_demo_data: false }, signOut: () => {} }),
}))

/** Every kind the backend can queue, read from the backend source so a new kind cannot ship untranslated. */
function backendKinds(): string[] {
  const src = readFileSync(join(process.cwd(), '..', 'backend', 'core', 'notifications.py'), 'utf8')
  const block = src.slice(src.indexOf('KINDS: dict'), src.indexOf('# Values a notification may carry'))
  return [...block.matchAll(/^\s+"([a-z_]+\.[a-z_]+)":/gm)].map((m) => m[1])
}

const PARAMS = { actor: 'Demo Buyer', crop: 'onion', quantity: '4.000', unit: 'quintal', amount: '7600.00', resource: 'Mahindra 575', fpo: 'Nashik FPO', count: 2, doc_type: 'land_record' }
const note = (over: Partial<AppNotification> = {}): AppNotification => ({
  id: 'n1', kind: 'order.placed', params: PARAMS, link_type: 'order', link_id: 'o1',
  read_at: null, created_at: new Date(Date.now() - 5 * 60_000).toISOString(), ...over,
})

let state: { items: AppNotification[]; unread: number }
let calls: { path: string; method: string }[]
beforeEach(async () => {
  calls = []
  state = { items: [note()], unread: 1 }
  h.api.mockReset()
  h.api.mockImplementation(async (path: string, opts?: { method?: string }) => {
    const method = opts?.method ?? 'GET'
    calls.push({ path, method })
    if (path.startsWith('/notifications/unread-count/')) return { unread_count: state.unread }
    if (path === '/notifications/read-all/') {
      state.items = state.items.map((n) => ({ ...n, read_at: n.read_at ?? 'now' }))
      state.unread = 0
      return { marked: 1, unread_count: 0 }
    }
    const m = path.match(/^\/notifications\/([^/]+)\/read\/$/)
    if (m) {
      state.items = state.items.map((n) => (n.id === m[1] ? { ...n, read_at: 'now' } : n))
      state.unread = state.items.filter((n) => !n.read_at).length
      return {}
    }
    if (path.startsWith('/notifications/')) return { count: state.items.length, next: null, previous: null, results: state.items, unread_count: state.unread }
    return {}
  })
  await i18n.changeLanguage('mr')
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>
}
function mount(path = '/notifications') {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <ToastProvider>
          <Routes>
            <Route element={<Shell />}>
              <Route path="/notifications" element={<NotificationsPage />} />
              <Route path="/orders/:id" element={<Where />} />
              <Route path="/home" element={<Where />} />
            </Route>
          </Routes>
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('every kind reads in every language', () => {
  const kinds = backendKinds()
  it('found the backend kinds', () => {
    expect(kinds.length).toBeGreaterThan(20) // presence first
    expect(kinds).toContain('order.placed')
  })
  it.each(['mr', 'hi', 'en'])('%s: a sentence for every kind, no raw key, no empty slot', async (lng) => {
    await i18n.changeLanguage(lng)
    const t = i18n.t.bind(i18n)
    const seen = new Set<string>()
    const fallback = t('notifications.kinds.unknown')
    expect(fallback.length).toBeGreaterThan(8) // presence first
    for (const kind of kinds) {
      const text = notificationText(t, { kind, params: PARAMS })
      expect(text.length, `${lng} ${kind} is empty`).toBeGreaterThan(8)
      expect(text, `${lng} ${kind} fell back to the generic sentence`).not.toBe(fallback)
      expect(text, `${lng} ${kind} shows a key`).not.toMatch(/notifications\.|\{\{|undefined/)
      expect(text, `${lng} ${kind} has an empty slot`).not.toMatch(/\s{2,}| ,|₹\s|₹$/)
      seen.add(text)
    }
    expect(seen.size).toBeGreaterThan(20) // the sentences differ from each other
    expect(notificationText(t, { kind: 'order.placed', params: PARAMS })).toContain('4')
  })
  it('an unknown kind from a newer server falls back to a plain sentence, never a key', async () => {
    const text = notificationText(i18n.t.bind(i18n), { kind: 'something.new', params: {} })
    expect(text.length).toBeGreaterThan(8)
    expect(text).not.toContain('notifications.')
  })
  it('plurals: one scheme and two schemes read differently in each language', async () => {
    for (const lng of ['mr', 'hi', 'en']) {
      await i18n.changeLanguage(lng)
      const one = notificationText(i18n.t.bind(i18n), { kind: 'schemes.newly_eligible', params: { count: 1 } })
      const two = notificationText(i18n.t.bind(i18n), { kind: 'schemes.newly_eligible', params: { count: 2 } })
      expect(one).toContain('1')
      expect(two).toContain('2')
      expect(one).not.toBe(two.replace('2', '1'))
    }
  })
  it('links go to the right screen', () => {
    expect(routeFor({ kind: 'order.placed', link_type: 'order', link_id: 'o9' })).toBe('/orders/o9')
    expect(routeFor({ kind: 'offer.received', link_type: 'offer', link_id: 'x' })).toBe('/offers')
    expect(routeFor({ kind: 'booking.requested', link_type: 'booking', link_id: 'x' })).toBe('/equipment/bookings')
    expect(routeFor({ kind: 'fpo.consent_granted', link_type: 'membership', link_id: 'x' })).toBe('/fpo')
    expect(routeFor({ kind: 'fpo.invited', link_type: 'membership', link_id: 'x' })).toBe('/memberships')
  })
})

describe('the bell', () => {
  it('shows the unread count, and 9+ above nine, with a 44px target', async () => {
    state.unread = 3
    mount()
    const badge = await screen.findByTestId('bell-badge')
    expect(badge.textContent).toBe('3')
    const bell = badge.closest('a')!
    expect(bell.getAttribute('href')).toBe('/notifications')
    expect(bell.className).toContain('btn') // .btn is min 48px square
    cleanup()
    state.unread = 14
    mount()
    expect((await screen.findByTestId('bell-badge')).textContent).toBe('9+')
  })
  it('has no badge when everything is read', async () => {
    state.unread = 0
    state.items = []
    mount()
    await screen.findByText(i18n.t('notifications.empty')) // presence first: the page rendered
    await waitFor(() => expect(calls.some((c) => c.path.includes('unread-count'))).toBe(true))
    expect(screen.queryByTestId('bell-badge')).toBeNull()
  })
  it('announces the count to a screen reader', async () => {
    state.unread = 2
    mount()
    const badge = await screen.findByTestId('bell-badge')
    expect(badge.closest('a')!.getAttribute('aria-label')).toBe(i18n.t('notifications.bellUnread', { count: 2 }))
  })
})

describe('polling every 30 seconds, only while the tab is visible', () => {
  it('polls only the count, stops when hidden, resumes when visible', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    mount('/home')
    const polls = () => calls.filter((c) => c.path === '/notifications/unread-count/').length
    await vi.waitFor(() => expect(polls()).toBe(1))
    await act(async () => { await vi.advanceTimersByTimeAsync(30_000) })
    expect(polls()).toBe(2) // presence first: it does poll while visible
    expect(calls.some((c) => c.path.startsWith('/notifications/?'))).toBe(false) // the list is not polled

    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' })
    document.dispatchEvent(new Event('visibilitychange', { bubbles: true }))
    await act(async () => { await vi.advanceTimersByTimeAsync(120_000) })
    expect(polls()).toBe(2) // nothing while hidden

    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' })
    document.dispatchEvent(new Event('visibilitychange', { bubbles: true }))
    await vi.waitFor(() => expect(polls()).toBe(3))
  })
})

describe('the page', () => {
  it('renders a card with the sentence, relative time and an unread mark', async () => {
    mount()
    const card = await screen.findByRole('button', { name: new RegExp(i18n.t('notifications.unread')) })
    expect(card.textContent).toContain('Demo Buyer')
    expect(card.textContent).toContain('कांदा')
    expect(card.textContent).not.toMatch(/notifications\.|\d{4}-\d\d/)
    expect(card.className).toContain('min-h-[64px]')
    expect(card.textContent).toMatch(/5|मिनिट/) // five minutes ago, in Marathi
  })
  it('tapping a card marks it read, opens the order and lowers the count', async () => {
    state.items = [note(), note({ id: 'n2', kind: 'order.confirmed', read_at: null })]
    state.unread = 2
    mount()
    expect((await screen.findByTestId('bell-badge')).textContent).toBe('2')
    fireEvent.click((await screen.findAllByRole('button', { name: new RegExp(i18n.t('notifications.unread')) }))[0])
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/orders/o1'))
    expect(calls.some((c) => c.method === 'POST' && c.path === '/notifications/n1/read/')).toBe(true)
    expect(state.unread).toBe(1)
  })
  it('Mark all read is within thumb reach, is disabled with nothing unread, and clears the badge', async () => {
    state.items = [note(), note({ id: 'n2', kind: 'order.confirmed' })]
    state.unread = 2
    mount()
    await screen.findByTestId('bell-badge')
    const bar = screen.getByTestId('thumb-action')
    expect(bar.className).toContain('fixed')
    const btn = bar.querySelector('button')!
    expect((btn as HTMLButtonElement).disabled).toBe(false)
    fireEvent.click(btn)
    await waitFor(() => expect(screen.queryByTestId('bell-badge')).toBeNull())
    expect(calls.some((c) => c.method === 'POST' && c.path === '/notifications/read-all/')).toBe(true)
    await waitFor(() => expect((screen.getByTestId('thumb-action').querySelector('button') as HTMLButtonElement).disabled).toBe(true))
  })
  it.each(['mr', 'hi', 'en'])('%s: the empty state has a title and a hint, no raw key', async (lng) => {
    await i18n.changeLanguage(lng)
    state.items = []
    state.unread = 0
    mount()
    const title = await screen.findByText(i18n.t('notifications.empty'))
    expect(title.textContent!.length).toBeGreaterThan(5)
    expect(screen.getByText(i18n.t('notifications.emptyHint'))).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/notifications\.[a-zA-Z]/)
  })
})
