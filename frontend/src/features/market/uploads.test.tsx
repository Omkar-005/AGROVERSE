// @vitest-environment jsdom
/**
 * D5: the upload screens. Renders the real PhotoSheet and DocumentsPage, picks a file through the
 * real hidden inputs, and asserts what is sent: a multipart body, the file compressed first, and
 * an idempotency key that changes between photos.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/ui/Toast'
import i18n from '../../lib/i18n'
import { DocumentsPage } from '../farmers/DocumentsPage'
import { PhotoSheet } from './PhotoSheet'
import type { Listing } from './types'

const api = vi.hoisted(() => vi.fn())
const compress = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async (orig) => ({ ...(await orig<typeof import('../../lib/api')>()), api }))
vi.mock('../../lib/image', () => ({ compressPhoto: compress, PHOTO_BUDGET_BYTES: 300 * 1024 }))

const listing = { id: 'l1', photos: [{ id: 'p1' }] } as unknown as Listing
const wrap = (ui: React.ReactNode) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false }, queries: { retry: false } } })}>
      <MemoryRouter><ToastProvider>{ui}</ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
const posts = () => api.mock.calls.filter((c) => c[1]?.method === 'POST')

beforeEach(async () => {
  localStorage.clear()
  api.mockReset()
  compress.mockReset()
  api.mockImplementation(async (path: string, opts?: { method?: string }) => {
    if (path.endsWith('/signed-url/')) return { url: '/x' }
    if (path === '/documents/' && !opts?.method) return { count: 0, next: null, previous: null, results: [] }
    if (path === '/market/listings/l1/') return listing
    return {}
  })
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

describe('PhotoSheet', () => {
  it('offers the camera directly and a gallery picker, both as real file inputs', () => {
    wrap(<PhotoSheet listing={listing} onClose={() => undefined} />)
    const cam = screen.getByTestId('camera-input') as HTMLInputElement
    expect(cam.getAttribute('capture')).toBe('environment')
    expect(cam.accept).toBe('image/*')
    expect((screen.getByTestId('gallery-input') as HTMLInputElement).getAttribute('capture')).toBeNull()
  })

  it('compresses first, then posts multipart with an idempotency key that is new for the next photo', async () => {
    const small = new File([new Uint8Array(120_000)], 'crop.jpg', { type: 'image/jpeg' })
    compress.mockResolvedValue(small)
    wrap(<PhotoSheet listing={listing} onClose={() => undefined} />)
    const big = new File([new Uint8Array(4_000_000)], 'IMG_1.png', { type: 'image/png' })
    fireEvent.change(screen.getByTestId('camera-input'), { target: { files: [big] } })
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(compress).toHaveBeenCalledWith(big)
    const [path, opts] = posts()[0]
    expect(path).toBe('/market/listings/l1/photos/')
    expect(opts.body).toBeInstanceOf(FormData)
    expect((opts.body as FormData).get('image')).toBeInstanceOf(File)
    expect(((opts.body as FormData).get('image') as File).size).toBe(120_000) // the small one, not 4 MB
    const firstKey = opts.idempotencyKey
    expect(firstKey).toBeTruthy()

    await waitFor(() => expect(screen.queryByRole('status')).toBeNull())
    fireEvent.change(screen.getByTestId('gallery-input'), { target: { files: [big] } })
    await waitFor(() => expect(posts()).toHaveLength(2))
    expect(posts()[1][1].idempotencyKey).not.toBe(firstKey)
  })

  it('stops offering uploads at six photos', () => {
    const full = { id: 'l1', photos: Array.from({ length: 6 }, (_, i) => ({ id: `p${i}` })) } as unknown as Listing
    api.mockImplementation(async () => full)
    wrap(<PhotoSheet listing={full} onClose={() => undefined} />)
    expect(screen.queryByTestId('camera-input')).toBeNull()
    expect(screen.getByText(/already has 6 photos/)).toBeTruthy()
  })
})

describe('DocumentsPage', () => {
  it('uploads a PDF as-is with its type, and an image through compression', async () => {
    compress.mockImplementation(async (f: File) => new File([new Uint8Array(90_000)], 'scan.jpg', { type: f.type }))
    wrap(<DocumentsPage />)
    await screen.findByText(i18n.t('documents.empty'))
    fireEvent.change(document.getElementById('doc-type')!, { target: { value: 'bank_proof' } })
    const pdf = new File([new Uint8Array(2_000_000)], 'passbook.pdf', { type: 'application/pdf' })
    fireEvent.change(screen.getByTestId('gallery-input'), { target: { files: [pdf] } })
    await waitFor(() => expect(posts()).toHaveLength(1))
    let form = posts()[0][1].body as FormData
    expect(form.get('doc_type')).toBe('bank_proof')
    expect((form.get('file') as File).size).toBe(2_000_000)
    expect(compress).not.toHaveBeenCalled() // a PDF is never recompressed

    const photo = new File([new Uint8Array(5_000_000)], 'p.jpg', { type: 'image/jpeg' })
    fireEvent.change(screen.getByTestId('camera-input'), { target: { files: [photo] } })
    await waitFor(() => expect(posts()).toHaveLength(2))
    form = posts()[1][1].body as FormData
    expect(compress).toHaveBeenCalledTimes(1)
    expect((form.get('file') as File).size).toBe(90_000)
  })
})
