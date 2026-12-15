import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from './ui/Button'

/**
 * Two ways in, both 44px+ and thumb-reachable: take a photo with the camera (opens the camera
 * directly on a phone, via `capture`) or choose an existing file. `allowPdf` adds PDF to the
 * chooser for documents. Nothing is uploaded here; the caller gets the raw File.
 */
export function FilePicker({
  onFile, busy, allowPdf = false,
}: { onFile: (file: File) => void; busy?: boolean; allowPdf?: boolean }) {
  const { t } = useTranslation()
  const camera = useRef<HTMLInputElement>(null)
  const gallery = useRef<HTMLInputElement>(null)
  const handle = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = '' // picking the same file twice must still fire
    if (file) onFile(file)
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <input ref={camera} type="file" accept="image/*" capture="environment" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={handle} data-testid="camera-input" />
      <input
        ref={gallery} type="file" accept={allowPdf ? 'image/*,application/pdf' : 'image/*'}
        className="sr-only" tabIndex={-1} aria-hidden="true" onChange={handle} data-testid="gallery-input"
      />
      <Button variant="accent" icon="camera" block disabled={busy} onClick={() => camera.current?.click()}>{t('files.takePhoto')}</Button>
      <Button variant="secondary" icon="file" block disabled={busy} onClick={() => gallery.current?.click()}>{t('files.choose')}</Button>
    </div>
  )
}
