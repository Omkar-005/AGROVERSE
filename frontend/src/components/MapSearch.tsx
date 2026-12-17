import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { searchPlaces, type Place } from '../lib/geocode'
import { Button } from './ui/Button'

type State = 'idle' | 'loading' | 'empty' | 'failed'

/** Search for a village, town or address, or use the phone's GPS, then pick that spot on the map. */
export function MapSearch({ onChoose }: { onChoose: (lat: number, lng: number) => void }) {
  const { t, i18n } = useTranslation()
  const [text, setText] = useState('')
  const [state, setState] = useState<State>('idle')
  const [results, setResults] = useState<Place[]>([])
  const [gpsFailed, setGpsFailed] = useState(false)
  const [locating, setLocating] = useState(false)
  const abort = useRef<AbortController | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!text.trim()) return
    abort.current?.abort()
    const ctl = new AbortController()
    abort.current = ctl
    setState('loading'); setResults([]); setGpsFailed(false)
    try {
      const found = await searchPlaces(text, i18n.language, ctl.signal)
      if (ctl.signal.aborted) return
      setResults(found)
      setState(found.length ? 'idle' : 'empty')
    } catch {
      if (!ctl.signal.aborted) setState('failed')
    }
  }

  const choose = (p: Place) => {
    setResults([]); setState('idle')
    onChoose(p.lat, p.lng)
  }

  const locate = () => {
    setGpsFailed(false); setResults([]); setState('idle')
    if (!navigator.geolocation) { setGpsFailed(true); return }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => { setLocating(false); onChoose(pos.coords.latitude, pos.coords.longitude) },
      () => { setLocating(false); setGpsFailed(true) }, // GPS often fails in the field: search and tapping still work
      { timeout: 10000, enableHighAccuracy: true },
    )
  }

  return (
    <div className="space-y-2">
      <form onSubmit={submit} role="search" className="flex gap-2">
        <input
          type="search"
          className="input min-w-0 flex-1"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={t('mapSearch.placeholder')}
          aria-label={t('mapSearch.label')}
          enterKeyHint="search"
          autoComplete="off"
          maxLength={120}
        />
        <Button type="submit" icon="search" loading={state === 'loading'} aria-label={t('mapSearch.button')} className="shrink-0">
          <span className="sr-only sm:not-sr-only">{t('mapSearch.button')}</span>
        </Button>
      </form>
      <Button variant="secondary" icon="target" block loading={locating} onClick={locate}>
        {t('mapSearch.myLocation')}
      </Button>

      {results.length > 0 && (
        <ul aria-label={t('mapSearch.results')} className="divide-y divide-line overflow-hidden rounded-md border border-line bg-paper">
          {results.map((p) => (
            <li key={`${p.lat},${p.lng},${p.label}`}>
              <button
                type="button"
                onClick={() => choose(p)}
                className="flex min-h-[48px] w-full items-center px-4 py-2 text-left text-base text-ink hover:bg-surface"
              >
                {p.label}
              </button>
            </li>
          ))}
        </ul>
      )}
      {state === 'empty' && <p role="status" className="muted">{t('mapSearch.none')}</p>}
      {state === 'failed' && <p role="status" className="text-sm font-semibold text-chilli">{t('mapSearch.failed')}</p>}
      {gpsFailed && <p role="status" className="text-sm font-semibold text-chilli">{t('mapSearch.gpsFailed')}</p>}
    </div>
  )
}
