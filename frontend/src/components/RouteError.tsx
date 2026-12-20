import { useRouteError } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { errorText, isChunkError, pageReload, reloadOnceFor } from '../lib/chunkReload'
import { Button } from './ui/Button'
import { Icon } from './ui/Icon'

/** React may render this screen more than once for one error; the reload is decided only once. */
const decided = new Map<string, boolean>()

export function resetDecisions(): void {
  decided.clear()
}

function shouldReload(error: unknown): boolean {
  if (!isChunkError(error)) return false
  const key = errorText(error)
  if (!decided.has(key)) decided.set(key, reloadOnceFor(error))
  return decided.get(key) as boolean
}

/**
 * The router's error screen. A farmer never sees the library's "Unexpected Application Error!"
 * or a raw exception message: a stale chunk after a redeploy reloads the page once by itself, and
 * if that does not help (or the error is something else) one friendly screen with one Reload
 * button is shown, in the active language.
 */
export function RouteError() {
  const error = useRouteError()
  const { t } = useTranslation()
  const stale = isChunkError(error)
  if (shouldReload(error)) return <p role="status" className="p-4 text-muted">{t('common.loading')}</p>
  return (
    <section role="alert" className="enter mx-auto my-8 flex max-w-md flex-col items-center gap-3 rounded-[var(--radius-card)] bg-tint-err p-6 text-center">
      <Icon name="alert" size={36} className="text-chilli" />
      <h1 className="text-lg font-semibold text-chilli">{t(stale ? 'errors.stale.title' : 'errors.crash.title')}</h1>
      <p className="text-ink">{t(stale ? 'errors.stale.body' : 'errors.crash.body')}</p>
      <Button block className="!min-h-[44px]" icon="refresh" onClick={() => pageReload.run()}>
        {t('errors.reload')}
      </Button>
    </section>
  )
}
