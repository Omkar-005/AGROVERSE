/**
 * After a redeploy, a tab that is still open asks for a hashed chunk (ListingsPage-<hash>.js) that
 * the server no longer has. The browser reports that as one of a few messages; we reload the page
 * once to pick up the new build, and never twice for the same chunk.
 */
const CHUNK_ERROR =
  /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS/i

export const FLAG_PREFIX = 'agroverse.chunk-reload:'

/** Indirection so tests can watch a reload without touching window.location. */
export const pageReload = { run: () => window.location.reload() }

export function errorText(error: unknown): string {
  if (error instanceof Error) return error.message
  if (typeof error === 'string') return error
  if (error && typeof error === 'object' && 'message' in error) return String((error as { message: unknown }).message)
  return ''
}

export function isChunkError(error: unknown): boolean {
  return CHUNK_ERROR.test(errorText(error))
}

/** "ListingsPage" from ".../assets/ListingsPage-Bv4R4XWr.js"; "unknown" when the message has no URL. */
export function chunkName(error: unknown): string {
  const m = errorText(error).match(/\/([^/\s"')?]+?)(?:-[A-Za-z0-9_-]{6,})?\.(?:js|css)\b/)
  return m?.[1] ?? 'unknown'
}

/**
 * Reload once for this chunk. Returns true when a reload was started, false when this chunk has
 * already been retried in this tab (the caller then shows the friendly screen instead).
 */
export function reloadOnceFor(error: unknown, storage: Storage = window.sessionStorage): boolean {
  const key = FLAG_PREFIX + chunkName(error)
  try {
    if (storage.getItem(key)) return false
    storage.setItem(key, String(Date.now()))
  } catch {
    return false // storage blocked: never risk a reload loop
  }
  pageReload.run()
  return true
}

/** Once the new build has been running for a while the flags are no longer needed. */
export function clearReloadFlags(storage: Storage = window.sessionStorage): void {
  try {
    for (const k of Object.keys(storage)) if (k.startsWith(FLAG_PREFIX)) storage.removeItem(k)
  } catch {
    /* nothing to clear */
  }
}
