// @vitest-environment node
/** public/sw.js: new builds take over, other caches go, pages are never served from a cache. */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it, vi } from 'vitest'

type Handler = (e: Record<string, unknown>) => void

function load() {
  const code = readFileSync(resolve(__dirname, '../../public/sw.js'), 'utf8')
  const handlers: Record<string, Handler> = {}
  const deleted: string[] = []
  const fonts = { match: vi.fn(async () => undefined), put: vi.fn() }
  const caches = {
    keys: async () => ['agroverse-fonts-v1', 'agroverse-fonts-v0', 'app-shell-old', 'workbox-precache'],
    delete: async (k: string) => { deleted.push(k); return true },
    open: async () => fonts,
  }
  const self = {
    addEventListener: (n: string, h: Handler) => { handlers[n] = h },
    skipWaiting: vi.fn(),
    clients: { claim: vi.fn(async () => undefined) },
  }
  const fetchMock = vi.fn(async () => ({ ok: true, clone: () => ({}) }))
  new Function('self', 'caches', 'fetch', 'location', code)(self, caches, fetchMock, { origin: 'https://farm.example' })
  return { handlers, deleted, self, fetchMock, fonts }
}

function request(url: string, mode = 'cors', method = 'GET') {
  const responses: Promise<unknown>[] = []
  return { event: { request: { url, mode, method }, respondWith: (p: Promise<unknown>) => responses.push(p) }, responses }
}

describe('service worker', () => {
  it('takes over at once and deletes every cache except the current font cache', async () => {
    const { handlers, deleted, self } = load()
    expect(Object.keys(handlers)).toEqual(expect.arrayContaining(['install', 'activate', 'fetch'])) // presence
    handlers.install({})
    expect(self.skipWaiting).toHaveBeenCalled()
    let done: Promise<unknown> = Promise.resolve()
    handlers.activate({ waitUntil: (p: Promise<unknown>) => { done = p } })
    await done
    expect(deleted.sort()).toEqual(['agroverse-fonts-v0', 'app-shell-old', 'workbox-precache'])
    expect(self.clients.claim).toHaveBeenCalled()
  })

  it('fetches a page from the network with no cache, never from a cache', async () => {
    const { handlers, fetchMock, fonts } = load()
    const { event, responses } = request('https://farm.example/listings', 'navigate')
    handlers.fetch(event)
    expect(responses).toHaveLength(1) // presence: it answered the page itself
    await responses[0]
    expect(fetchMock).toHaveBeenCalledWith(event.request, { cache: 'no-store' })
    expect(fonts.match).not.toHaveBeenCalled()
  })

  it('leaves app chunks alone and caches only fonts', async () => {
    const { handlers, fonts } = load()
    const chunk = request('https://farm.example/assets/ListingsPage-Bv4R4XWr.js')
    handlers.fetch(chunk.event)
    expect(chunk.responses).toHaveLength(0) // not intercepted, so never cached
    const font = request('https://farm.example/fonts/a.woff2')
    handlers.fetch(font.event)
    expect(font.responses).toHaveLength(1)
    await font.responses[0]
    expect(fonts.put).toHaveBeenCalled()
  })
})
