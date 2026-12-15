import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorList } from '../../components/ErrorList'
import { Field } from '../../components/Field'
import { FilePicker } from '../../components/FilePicker'
import { PageHeader } from '../../components/PageHeader'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { SkeletonCards } from '../../components/ui/Skeleton'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { useToast } from '../../components/ui/Toast'
import { api } from '../../lib/api'
import { compressPhoto } from '../../lib/image'
import type { Page } from '../../lib/types'

const TYPES = ['land_record', 'id_proof', 'bank_proof', 'other'] as const
interface Doc { id: string; doc_type: string; original_name: string; content_type: string; size_bytes: number; created_at: string }

const kb = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)

/** The farmer's own documents. Private: every view goes through a 120-second signed link. */
export function DocumentsPage() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const [type, setType] = useState<(typeof TYPES)[number]>('land_record')
  const [confirming, setConfirming] = useState<string | null>(null)
  const key = useRef(crypto.randomUUID())
  const docs = useQuery({ queryKey: ['documents'], queryFn: () => api<Page<Doc>>('/documents/') })
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const ready = file.type.startsWith('image/') ? await compressPhoto(file) : file
      const form = new FormData()
      form.append('doc_type', type)
      form.append('file', ready, ready.name)
      return api('/documents/', { method: 'POST', body: form, idempotencyKey: key.current })
    },
    onSuccess: () => {
      key.current = crypto.randomUUID()
      toast(t('documents.added'))
      return qc.invalidateQueries({ queryKey: ['documents'] })
    },
  })
  const view = useMutation({
    mutationFn: (id: string) => api<{ url: string }>(`/documents/${id}/signed-url/`),
    onSuccess: (r) => { window.open(r.url, '_blank', 'noopener') },
  })
  const remove = useMutation({
    mutationFn: (id: string) => api(`/documents/${id}/`, { method: 'DELETE' }),
    onSuccess: () => {
      setConfirming(null)
      toast(t('documents.deleted'))
      return qc.invalidateQueries({ queryKey: ['documents'] })
    },
  })
  const rows = docs.data?.results ?? []
  return (
    <div className="space-y-4">
      <PageHeader title={t('documents.title')} />
      <p className="muted">{t('documents.privacy')}</p>
      <Card className="space-y-3">
        <Field label={t('documents.type')} htmlFor="doc-type">
          <select id="doc-type" className="input" value={type} onChange={(e) => setType(e.target.value as typeof type)}>
            {TYPES.map((x) => <option key={x} value={x}>{t(`documents.types.${x}`)}</option>)}
          </select>
        </Field>
        <FilePicker allowPdf busy={upload.isPending} onFile={(f) => upload.mutate(f)} />
        {upload.isPending && <p role="status">{t('documents.uploading')}</p>}
        <ErrorList error={upload.error} />
      </Card>
      {docs.isLoading && <SkeletonCards />}
      {docs.isError && <ErrorState error={docs.error} onRetry={() => void docs.refetch()} />}
      {docs.isSuccess && rows.length === 0 && <EmptyState title={t('documents.empty')} hint={t('documents.emptyHint')} />}
      <ul className="space-y-3">
        {rows.map((d) => (
          <Card as="li" key={d.id} className="space-y-2">
            <p className="font-semibold">{t(`documents.types.${d.doc_type}`, { defaultValue: d.doc_type })}</p>
            <p className="text-sm muted">{d.original_name} · {kb(d.size_bytes)}</p>
            <div className="grid gap-2 sm:grid-cols-2">
              <Button variant="secondary" icon="file" loading={view.isPending && view.variables === d.id} onClick={() => view.mutate(d.id)}>{t('documents.view')}</Button>
              {confirming === d.id ? (
                <div className="grid grid-cols-2 gap-2">
                  <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(d.id)}>{t('documents.confirmDelete')}</Button>
                  <Button variant="ghost" onClick={() => setConfirming(null)}>{t('documents.keep')}</Button>
                </div>
              ) : (
                <Button variant="ghost" onClick={() => setConfirming(d.id)}>{t('documents.delete')}</Button>
              )}
            </div>
          </Card>
        ))}
      </ul>
      <ErrorList error={view.error ?? remove.error} />
    </div>
  )
}
