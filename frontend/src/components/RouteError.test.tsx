// @vitest-environment jsdom
/** A stale chunk after a redeploy reloads once, then shows a friendly screen; never the raw error. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { RouterProvider, createMemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { RouteError, resetDecisions } from './RouteError'
import i18n from '../lib/i18n'
import { FLAG_PREFIX, chunkName, clearReloadFlags, isChunkError, pageReload, reloadOnceFor } from '../lib/chunkReload'

const STALE = 'Failed to fetch dynamically imported module: https://farm.example/assets/ListingsPage-Bv4R4XWr.js'
const RAW = /Failed to fetch dynamically imported module|Unexpected Application Error|error loading dynamically|ListingsPage-/i

function Boom({ message }: { message: string }): React.ReactElement {
  throw new TypeError(message)
}

function mount(message: string) {
  const router = createMemoryRouter([{ path: '/', element: <Boom message={message} />, errorElement: <RouteError /> }])
  return render(<RouterProvider router={router} />)
}

describe('stale chunk detection', () => {
  it('recognises the browser messages and the chunk name, and ignores other errors', () => {
    expect(isChunkError(new TypeError(STALE))).toBe(true) // presence first
    expect(isChunkError(new TypeError('error loading dynamically imported module: /assets/a-12345678.js'))).toBe(true)
    expect(isChunkError(new TypeError('Importing a module script failed.'))).toBe(true)
    expect(isChunkError(new Error('Cannot read properties of undefined'))).toBe(false)
    expect(chunkName(new TypeError(STALE))).toBe('ListingsPage')
    expect(chunkName(new Error('nothing here'))).toBe('unknown')
  })

  it('reloads once per chunk and then refuses, so it cannot loop', () => {
    const reload = vi.spyOn(pageReload, 'run').mockImplementation(() => undefined)
    const store = window.sessionStorage
    store.clear()
    expect(reloadOnceFor(new TypeError(STALE), store)).toBe(true)
    expect(reload).toHaveBeenCalledTimes(1)
    expect(store.getItem(FLAG_PREFIX + 'ListingsPage')).toBeTruthy()
    expect(reloadOnceFor(new TypeError(STALE), store)).toBe(false) // same chunk: no second reload
    expect(reload).toHaveBeenCalledTimes(1)
    expect(reloadOnceFor(new TypeError(STALE.replace('ListingsPage', 'OrdersPage')), store)).toBe(true) // another chunk
    expect(reload).toHaveBeenCalledTimes(2)
    clearReloadFlags(store)
    expect(Object.keys(store).some((k) => k.startsWith(FLAG_PREFIX))).toBe(false)
    reload.mockRestore()
  })

  it('never reloads when storage is blocked', () => {
    const reload = vi.spyOn(pageReload, 'run').mockImplementation(() => undefined)
    const blocked = { getItem: () => { throw new Error('blocked') }, setItem: () => { throw new Error('blocked') } } as unknown as Storage
    expect(reloadOnceFor(new TypeError(STALE), blocked)).toBe(false)
    expect(reload).not.toHaveBeenCalled()
    reload.mockRestore()
  })
})

describe('router error screen', () => {
  beforeEach(async () => { window.sessionStorage.clear(); resetDecisions(); await i18n.changeLanguage('mr') })
  afterEach(() => { cleanup(); vi.restoreAllMocks() })

  it('reloads the page once on a stale chunk and shows no raw error while it does', () => {
    const reload = vi.spyOn(pageReload, 'run').mockImplementation(() => undefined)
    mount(STALE)
    expect(reload).toHaveBeenCalledTimes(1) // presence: the reload happened
    expect(screen.getByRole('status')).toBeTruthy()
    expect(document.body.textContent).not.toMatch(RAW)
  })

  for (const lng of ['mr', 'hi', 'en']) {
    it(`after the one reload, shows the friendly screen in ${lng} with a 44px Reload button`, async () => {
      await i18n.changeLanguage(lng)
      window.sessionStorage.setItem(FLAG_PREFIX + 'ListingsPage', '1') // the reload already happened
      const reload = vi.spyOn(pageReload, 'run').mockImplementation(() => undefined)
      mount(STALE)
      expect(reload).not.toHaveBeenCalled() // no loop
      const title = i18n.t('errors.stale.title')
      expect(title).not.toBe('errors.stale.title') // a real translation, not a raw key
      expect((screen.getByRole('alert').textContent ?? '').length).toBeGreaterThan(20) // presence first
      expect(screen.getByText(title)).toBeTruthy()
      expect(screen.getByText(i18n.t('errors.stale.body'))).toBeTruthy()
      const button = screen.getByRole('button', { name: i18n.t('errors.reload') })
      expect(button.className).toMatch(/min-h-\[44px\]/)
      expect(document.body.textContent).not.toMatch(RAW)
      expect(document.body.textContent).not.toMatch(/errors\./) // no raw i18n key
      fireEvent.click(button)
      expect(reload).toHaveBeenCalledTimes(1)
    })
  }

  it('shows the same friendly screen for any other crash, without the raw message', () => {
    mount('Cannot read properties of undefined (reading secret)')
    expect(screen.getByText(i18n.t('errors.crash.title'))).toBeTruthy() // presence first
    expect(document.body.textContent).not.toMatch(/Cannot read properties|secret|Unexpected Application Error/)
  })
})
