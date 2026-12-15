import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorList } from '../../components/ErrorList'
import { FilePicker } from '../../components/FilePicker'
import { Sheet } from '../../components/ui/Sheet'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { compressPhoto } from '../../lib/image'
import type { Listing } from './types'

const MAX_PHOTOS = 6 // mirrors the server's limit

function Thumb({ listingId, photoId }: { listingId: string; photoId: string }) {
  const { t } = useTranslation()
  // The URL is a 120-second signed token, so it is fetched on demand and never stored.
  const url = useQuery({
    queryKey: ['photo-url', listingId, photoId],
    queryFn: () => api<{ url: string }>(`/market/listings/${listingId}/photos/${photoId}/signed-url/`),
    staleTime: 60_000,
  })
  return url.data
    ? <img src={url.data.url} alt={t('photos.alt')} className="aspect-square w-full rounded-[var(--radius-control)] object-cover" />
    : <div className="aspect-square w-full animate-pulse rounded-[var(--radius-control)] bg-[#EFE9D8]" aria-hidden="true" />
}

/** Add produce photos to a listing: camera or gallery, compressed on the phone before upload. */
export function PhotoSheet({ listing, onClose }: { listing: Listing | null; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [size, setSize] = useState<string | null>(null)
  const key = useRef(crypto.randomUUID()) // one key per attempt: a dropped connection can resend safely
  const fresh = useQuery({
    queryKey: ['listing', listing?.id],
    queryFn: () => api<Listing>(`/market/listings/${listing!.id}/`),
    enabled: !!listing,
    initialData: listing ?? undefined,
  })
  const photos = fresh.data?.photos ?? []
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const small = await compressPhoto(file)
      setSize(`${Math.max(1, Math.round(small.size / 1024))} KB`)
      const form = new FormData()
      form.append('image', small, small.name)
      return api(`/market/listings/${listing!.id}/photos/`, { method: 'POST', body: form, idempotencyKey: key.current })
    },
    onSuccess: () => {
      key.current = crypto.randomUUID() // the next photo is a new action
      toast(t('photos.added'))
      void qc.invalidateQueries({ queryKey: ['listing', listing?.id] })
      return qc.invalidateQueries({ queryKey: ['listings'] })
    },
  })
  if (!listing) return null
  return (
    <Sheet open title={t('photos.title')} onClose={onClose}>
      <div className="space-y-4">
        <p className="muted">{t('photos.hint', { max: MAX_PHOTOS })}</p>
        {photos.length > 0 ? (
          <ul className="grid grid-cols-3 gap-2">
            {photos.map((p) => <li key={p.id}><Thumb listingId={listing.id} photoId={p.id} /></li>)}
          </ul>
        ) : (
          <p className="rounded-[var(--radius-control)] bg-tint-info p-3">{t('photos.none')}</p>
        )}
        {photos.length < MAX_PHOTOS ? (
          <FilePicker busy={upload.isPending} onFile={(f) => upload.mutate(f)} />
        ) : (
          <p className="font-semibold">{t('photos.full', { max: MAX_PHOTOS })}</p>
        )}
        {upload.isPending && <p role="status">{t('photos.uploading')}</p>}
        {size && upload.isSuccess && <p className="text-sm muted">{t('photos.size', { size })}</p>}
        <ErrorList error={upload.error} />
      </div>
    </Sheet>
  )
}
