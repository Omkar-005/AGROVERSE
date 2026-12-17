// @vitest-environment jsdom
/** Place search and GPS on the map step: the chosen spot reaches the map, failures fall back to tapping. */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import i18n from '../lib/i18n'
import { searchPlaces } from '../lib/geocode'
import { MapSearch } from './MapSearch'

const NASHIK_ROW = { display_name: 'Nashik, Maharashtra, India', lat: '19.9975', lon: '73.7898' }

function mockFetch(body: unknown, ok = true) {
  const f = vi.fn().mockResolvedValue({ ok, status: ok ? 200 : 503, json: async () => body })
  vi.stubGlobal('fetch', f)
  return f
}

describe('MapSearch', () => {
  beforeEach(async () => { await i18n.changeLanguage('en') })
  afterEach(() => { cleanup(); vi.unstubAllGlobals() })

  it('searches on submit and sends the chosen result to the map', async () => {
    const f = mockFetch([NASHIK_ROW])
    const onChoose = vi.fn()
    render(<MapSearch onChoose={onChoose} />)
    fireEvent.change(screen.getByLabelText('Search for a place'), { target: { value: 'Nashik' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    const item = await screen.findByRole('button', { name: 'Nashik, Maharashtra, India' })
    // presence first: the request really went out, restricted to India, before we trust anything below
    expect(f).toHaveBeenCalledTimes(1)
    const url = String(f.mock.calls[0][0])
    expect(url).toContain('nominatim.openstreetmap.org/search')
    expect(url).toContain('countrycodes=in')
    expect(url).toContain('q=Nashik')
    expect(onChoose).not.toHaveBeenCalled() // nothing is picked until the person taps a result
    fireEvent.click(item)
    expect(onChoose).toHaveBeenCalledWith(19.9975, 73.7898)
    expect(screen.queryByRole('list')).toBeNull()
  })

  it('does not call the server for an empty search', () => {
    const f = mockFetch([])
    render(<MapSearch onChoose={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(screen.getByLabelText('Search for a place')).toBeTruthy()
    expect(f).not.toHaveBeenCalled()
  })

  it('says so when nothing is found', async () => {
    mockFetch([])
    render(<MapSearch onChoose={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Search for a place'), { target: { value: 'zzzz' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect((await screen.findByRole('status')).textContent).toMatch(/No place found/)
  })

  it('tells the person to tap the map when the search server fails', async () => {
    mockFetch({}, false)
    render(<MapSearch onChoose={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Search for a place'), { target: { value: 'Nashik' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect((await screen.findByRole('status')).textContent).toMatch(/tap the map/)
  })

  it('uses the GPS fix', async () => {
    vi.stubGlobal('navigator', { ...navigator, geolocation: { getCurrentPosition: (ok: PositionCallback) => ok({ coords: { latitude: 20.01, longitude: 73.79 } } as GeolocationPosition) } })
    const onChoose = vi.fn()
    render(<MapSearch onChoose={onChoose} />)
    fireEvent.click(screen.getByRole('button', { name: 'Use my current location' }))
    await waitFor(() => expect(onChoose).toHaveBeenCalledWith(20.01, 73.79))
  })

  it('shows a fallback message when GPS is refused', async () => {
    vi.stubGlobal('navigator', { ...navigator, geolocation: { getCurrentPosition: (_ok: PositionCallback, bad: PositionErrorCallback) => bad({ code: 1 } as GeolocationPositionError) } })
    const onChoose = vi.fn()
    render(<MapSearch onChoose={onChoose} />)
    fireEvent.click(screen.getByRole('button', { name: 'Use my current location' }))
    expect((await screen.findByRole('status')).textContent).toMatch(/Could not get your location/)
    expect(onChoose).not.toHaveBeenCalled()
  })
})

describe('searchPlaces', () => {
  afterEach(() => vi.unstubAllGlobals())
  it('drops rows without usable coordinates', async () => {
    mockFetch([NASHIK_ROW, { display_name: 'Bad', lat: 'x', lon: '1' }, { display_name: '', lat: '1', lon: '2' }, { display_name: 'Off', lat: '95', lon: '1' }])
    const rows = await searchPlaces('x', 'en')
    expect(rows).toEqual([{ label: 'Nashik, Maharashtra, India', lat: 19.9975, lng: 73.7898 }])
  })
  it('rejects a non-list response', async () => {
    mockFetch({ error: 'x' })
    await expect(searchPlaces('x', 'en')).rejects.toThrow()
  })
})
