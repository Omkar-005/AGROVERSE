import React from 'react'
import ReactDOM from 'react-dom/client'
import { App } from './app/App'
import './index.css'
import './lib/i18n'
import { clearReloadFlags, reloadOnceFor } from './lib/chunkReload'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)

// A chunk that fails to preload after a redeploy: reload once (the router's error screen covers
// chunks that fail while rendering a route).
window.addEventListener('vite:preloadError', (event) => {
  if (reloadOnceFor((event as unknown as { payload?: unknown }).payload ?? 'preload')) event.preventDefault()
})
// The new build has been running for a while: forget the one-reload flags.
window.setTimeout(clearReloadFlags, 15000)

// Font cache and no-stale-page guard (see public/sw.js). Production only: the dev server must
// never serve cached files. updateViaCache none + update() so a new worker is found on each visit.
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    void navigator.serviceWorker
      .register('/sw.js', { updateViaCache: 'none' })
      .then((reg) => reg.update())
      .catch(() => undefined)
  })
}
